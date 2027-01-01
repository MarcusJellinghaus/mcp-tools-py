"""Rows decided by the tool wrapper: busy, sleep range, long and unexpected errors."""

import re
import threading
from collections.abc import Callable
from pathlib import Path

import anyio
import pytest
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.shared.memory import create_connected_server_and_client_session

from mcp_tools_py.utils import mcp_protocols
from mcp_tools_py.utils.mcp_protocols import GuardedMCP
from mcp_tools_py.utils.report_budget import GUARD_HINT
from mcp_tools_py.utils.tool_wrapper import ToolFailure
from tests.test_is_error._session import call_tool, result_text

WAIT = 5.0


def _server() -> tuple[FastMCP, GuardedMCP]:
    fastmcp = FastMCP("test")
    return fastmcp, GuardedMCP(fastmcp, error_class=ToolError)


async def _wait_for(predicate: Callable[[], bool]) -> None:
    with anyio.fail_after(WAIT):
        while not predicate():
            await anyio.sleep(0.01)


async def _call(fastmcp: FastMCP, name: str) -> tuple[bool, str]:
    async with create_connected_server_and_client_session(fastmcp) as session:
        result = await session.call_tool(name, {})
    return bool(result.isError), result_text(result)


@pytest.mark.asyncio
async def test_busy_call_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """A call that gives up waiting for the lock arrives with isError and the busy text."""
    monkeypatch.setattr(mcp_protocols, "LOCK_WAIT_SECONDS", 0.1)
    fastmcp, guarded = _server()
    started = threading.Event()
    release = threading.Event()

    @guarded.tool()
    def slow_tool() -> str:
        started.set()
        release.wait(timeout=WAIT)
        return "done"

    async with create_connected_server_and_client_session(fastmcp) as session:
        async with anyio.create_task_group() as tg:
            tg.start_soon(session.call_tool, "slow_tool", {})
            try:
                await _wait_for(started.is_set)
                second = await session.call_tool("slow_tool", {})
            finally:
                release.set()

    assert second.isError
    assert re.search(
        r"slow_tool is already running in this server \(started \d+ s ago\); "
        r"retry when it finishes\.",
        result_text(second),
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("seconds", "message"),
    [(-1, "sleep_seconds must be >= 0."), (301, "sleep_seconds must be <= 300.")],
)
async def test_sleep_out_of_range_is_an_error(
    tmp_path: Path, seconds: float, message: str
) -> None:
    """An out-of-range sleep_seconds is an invalid argument."""
    is_error, text = await call_tool(tmp_path, "sleep", {"sleep_seconds": seconds})
    assert is_error
    assert message in text


@pytest.mark.asyncio
async def test_sleep_in_range_is_not_an_error(tmp_path: Path) -> None:
    """sleep(0) works."""
    is_error, text = await call_tool(tmp_path, "sleep", {"sleep_seconds": 0})
    assert not is_error
    assert text == "Slept for 0.0 seconds."


@pytest.mark.asyncio
async def test_long_failure_message_is_bounded() -> None:
    """A 1 000-line ToolFailure is bounded like a reply: tail kept, hint added."""
    fastmcp, guarded = _server()

    @guarded.tool()
    def failing() -> str:
        raise ToolFailure("\n".join(f"line {i}" for i in range(1000)))

    is_error, text = await _call(fastmcp, "failing")
    assert is_error
    assert "line 999" in text
    assert "line 500" not in text
    assert GUARD_HINT in text


@pytest.mark.asyncio
async def test_unexpected_exception_is_an_error() -> None:
    """Any other exception from a tool also arrives with isError."""
    fastmcp, guarded = _server()

    @guarded.tool()
    def broken() -> str:
        raise KeyError("missing")

    is_error, _ = await _call(fastmcp, "broken")
    assert is_error


@pytest.mark.asyncio
async def test_text_reply_is_not_an_error() -> None:
    """A returned text arrives unchanged, without isError."""
    fastmcp, guarded = _server()

    @guarded.tool()
    def working() -> str:
        return "all good"

    is_error, text = await _call(fastmcp, "working")
    assert not is_error
    assert text == "all good"
