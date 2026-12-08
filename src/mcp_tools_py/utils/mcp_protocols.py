"""Structural types for the subset of FastMCP this server uses."""

import asyncio
import functools
import logging
import threading
import time
from collections.abc import Callable
from typing import Any, Protocol

from mcp_tools_py.utils.report_budget import guard_output

logger = logging.getLogger(__name__)

# Seconds a call waits for its lock before returning the busy reply.
# Read at call time, so tests can patch it.
LOCK_WAIT_SECONDS: float = 10.0
LOCK_KEY_ATTR = "__lock_key__"
# Tool name -> lock key; tools not listed use their own name; None = unlocked.
TOOL_LOCK_KEYS: dict[str, str | None] = {
    "run_format_code": "project-writes",
    "run_ruff_fix": "project-writes",
    "move_symbol": "project-writes",
    "move_module": "project-writes",
    "rename_symbol": "project-writes",
    "list_symbols": "jedi",
    "find_references": "jedi",
    "get_library_source": None,
    "search_library_files": None,
    "sleep": None,
}


def _busy_message(tool: str | None, elapsed: float) -> str:
    """Build the reply for a call that gave up waiting for a lock.

    Args:
        tool: Name of the tool holding the lock, or None if it was just released.
        elapsed: Seconds since the holder acquired the lock.

    Returns:
        One line naming the holder and its floored run time, or a generic line
        without a tool name when `tool` is None.
    """
    if tool is None:
        return (
            "A call sharing this tool's lock is already running in this server; "
            "retry when it finishes."
        )
    started = f"{int(elapsed)} s" if elapsed < 60 else f"{int(elapsed // 60)} min"
    return (
        f"{tool} is already running in this server (started {started} ago); "
        "retry when it finishes."
    )


class ToolDecorator(Protocol):
    """Protocol for an MCP tool-registration decorator."""

    def __call__(self, func: Callable[..., Any]) -> Callable[..., Any]:
        """Register `func` as an MCP tool and return it."""
        ...


class FastMCPProtocol(Protocol):
    """Subset of FastMCP's surface used by ToolServer."""

    def tool(self) -> ToolDecorator:
        """Return a decorator that registers a tool."""
        ...

    def run(self) -> None:
        """Run the MCP server event loop."""
        ...


GUARD_ATTR = "__output_guarded__"


class GuardedMCP:
    """FastMCPProtocol wrapper whose tool() bounds output and runs tools off the loop.

    Each tool runs in a worker thread. Tools sharing a lock key (see
    TOOL_LOCK_KEYS) run one at a time; a call that waits more than
    LOCK_WAIT_SECONDS returns a busy message instead.
    """

    def __init__(self, mcp: FastMCPProtocol) -> None:
        """Wrap `mcp`; registrations go through the global output guard."""
        self._mcp = mcp
        self._locks: dict[str, threading.Lock] = {}
        self._holders: dict[str, tuple[str, float]] = {}

    def tool(self) -> ToolDecorator:
        """Return a decorator that guards `func`'s output and registers it."""
        register = self._mcp.tool()

        def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
            name = func.__name__
            key = TOOL_LOCK_KEYS.get(name, name)

            @functools.wraps(func)
            def guarded(*args: Any, **kwargs: Any) -> Any:
                result = func(*args, **kwargs)
                if isinstance(result, str):
                    return guard_output(result)
                return result

            locked_call = None if key is None else self._locked(name, key, guarded)

            # FastMCP awaits a tool only if inspect.iscoroutinefunction(fn) is
            # true, which does not follow __wrapped__: the registered wrapper
            # itself must be `async def`, or sync tools run on the event loop.
            @functools.wraps(func)
            async def wrapper(*args: Any, **kwargs: Any) -> Any:
                if locked_call is None:
                    return await asyncio.to_thread(guarded, *args, **kwargs)
                cancelled = threading.Event()
                try:
                    return await asyncio.to_thread(locked_call, cancelled, args, kwargs)
                except asyncio.CancelledError:
                    cancelled.set()
                    logger.debug("%s cancelled", name)
                    raise

            setattr(wrapper, GUARD_ATTR, True)
            setattr(wrapper, LOCK_KEY_ATTR, key)
            return register(wrapper)

        return decorator

    def _locked(
        self, name: str, key: str, guarded: Callable[..., Any]
    ) -> Callable[..., Any]:
        """Return a worker-thread function running `guarded` under `key`'s lock."""
        lock = self._locks.setdefault(key, threading.Lock())

        # The lock is a threading.Lock taken inside the worker thread, not an
        # asyncio lock held by the coroutine: a cancelled call's thread keeps
        # running, and it must keep holding the lock until its work ends.
        def locked_call(
            cancelled: threading.Event,
            args: tuple[Any, ...],
            kwargs: dict[str, Any],
        ) -> Any:
            logger.debug("waiting for lock %s", key)
            if not lock.acquire(timeout=LOCK_WAIT_SECONDS):
                holder = self._holders.get(key)
                if holder is None:
                    message = _busy_message(None, 0.0)
                else:
                    message = _busy_message(holder[0], time.monotonic() - holder[1])
                logger.info("%s busy: %s", name, message)
                return message
            try:
                if cancelled.is_set():
                    logger.debug(
                        "%s skipped: cancelled while waiting for lock %s", name, key
                    )
                    return ""  # nobody receives it
                self._holders[key] = (name, time.monotonic())
                try:
                    return guarded(*args, **kwargs)
                finally:
                    self._holders.pop(key, None)
            finally:
                lock.release()

        return locked_call

    def run(self) -> None:
        """Run the wrapped MCP server."""
        self._mcp.run()
