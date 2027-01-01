"""Tool calls run off the event loop and are serialised per lock key.

Fake tools block on bounded waits (`timeout=WAIT`): if a call ran on the event
loop itself, the loop would block, so an unbounded wait would hang the test.
Every event is set in `finally`, because loop teardown joins executor threads
without a timeout.
"""

import logging
import re
import threading
from collections.abc import Callable

import anyio
import pytest
from mcp import types
from mcp.client.session import ClientSession
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.shared.exceptions import McpError
from mcp.shared.memory import create_connected_server_and_client_session

from mcp_tools_py.utils import mcp_protocols
from mcp_tools_py.utils.mcp_protocols import GuardedMCP

LOGGER = "mcp_tools_py.utils.mcp_protocols"
WAIT = 5.0


def _busy_pattern(tool: str) -> str:
    return (
        rf"{tool} is already running in this server \(started \d+ s ago\); "
        r"retry when it finishes\."
    )


def _server() -> tuple[FastMCP, GuardedMCP]:
    fastmcp = FastMCP("test")
    return fastmcp, GuardedMCP(fastmcp, error_class=ToolError)


def _text(result: types.CallToolResult) -> str:
    content = result.content[0]
    assert isinstance(content, types.TextContent)
    return content.text


async def _wait_for(predicate: Callable[[], bool]) -> None:
    with anyio.fail_after(WAIT):
        while not predicate():
            await anyio.sleep(0.01)


def _log_count(caplog: pytest.LogCaptureFixture, message: str) -> int:
    return sum(1 for record in caplog.records if record.getMessage() == message)


def _next_request_id(session: ClientSession) -> int:
    return session._request_id  # pylint: disable=protected-access


async def _cancel(session: ClientSession, request_id: int) -> None:
    await session.send_notification(
        types.ClientNotification(
            types.CancelledNotification(
                params=types.CancelledNotificationParams(requestId=request_id)
            )
        )
    )


@pytest.mark.asyncio
async def test_fast_call_finishes_while_slow_call_runs() -> None:
    """A different tool answers while a slow one is still running."""
    fastmcp, guarded = _server()
    started = threading.Event()
    release = threading.Event()
    order: list[str] = []

    @guarded.tool()
    def slow_tool() -> str:
        started.set()
        release.wait(timeout=WAIT)
        order.append("slow")
        return "slow"

    @guarded.tool()
    def fast_tool() -> str:
        order.append("fast")
        return "fast"

    async with create_connected_server_and_client_session(fastmcp) as session:
        async with anyio.create_task_group() as tg:
            tg.start_soon(session.call_tool, "slow_tool", {})
            try:
                await _wait_for(started.is_set)
                with anyio.fail_after(WAIT):
                    await session.call_tool("fast_tool", {})
            finally:
                release.set()

    assert order == ["fast", "slow"]


@pytest.mark.asyncio
async def test_second_call_of_same_tool_gets_busy_reply(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A call waiting longer than the limit for its own tool gets the busy text."""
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
    assert re.search(_busy_pattern("slow_tool"), _text(second))


@pytest.mark.asyncio
async def test_shared_key_busy_reply_names_the_holder(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Tools sharing a key exclude each other; the busy text names the running one."""
    monkeypatch.setattr(mcp_protocols, "LOCK_WAIT_SECONDS", 0.1)
    fastmcp, guarded = _server()
    started = threading.Event()
    release = threading.Event()

    @guarded.tool()
    def move_symbol() -> str:
        started.set()
        release.wait(timeout=WAIT)
        return "moved"

    @guarded.tool()
    def rename_symbol() -> str:
        return "renamed"

    async with create_connected_server_and_client_session(fastmcp) as session:
        async with anyio.create_task_group() as tg:
            tg.start_soon(session.call_tool, "move_symbol", {})
            try:
                await _wait_for(started.is_set)
                second = await session.call_tool("rename_symbol", {})
            finally:
                release.set()

    text = _text(second)
    assert second.isError
    assert re.search(_busy_pattern("move_symbol"), text)
    assert "rename_symbol is already running" not in text


@pytest.mark.asyncio
async def test_unlocked_tool_calls_overlap() -> None:
    """Two calls of an unlocked tool run at the same time."""
    fastmcp, guarded = _server()
    barrier = threading.Barrier(2, timeout=WAIT)
    results: list[str] = []

    @guarded.tool()
    def sleep() -> str:
        barrier.wait()
        return "ok"

    async def call() -> None:
        results.append(_text(await session.call_tool("sleep", {})))

    async with create_connected_server_and_client_session(fastmcp) as session:
        try:
            async with anyio.create_task_group() as tg:
                tg.start_soon(call)
                tg.start_soon(call)
        finally:
            barrier.abort()

    assert results == ["ok", "ok"]


@pytest.mark.asyncio
async def test_cancelled_call_keeps_its_lock_until_the_thread_finishes(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A cancelled call's thread holds the lock; it is free once the thread ends."""
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    monkeypatch.setattr(mcp_protocols, "LOCK_WAIT_SECONDS", 0.1)
    fastmcp, guarded = _server()
    started = threading.Event()
    release = threading.Event()
    finished = threading.Event()

    @guarded.tool()
    def slow_tool() -> str:
        try:
            started.set()
            release.wait(timeout=WAIT)
            return "done"
        finally:
            finished.set()

    async def cancelled_call() -> None:
        with pytest.raises(McpError):
            await session.call_tool("slow_tool", {})

    async with create_connected_server_and_client_session(fastmcp) as session:
        await session.list_tools()
        request_id = _next_request_id(session)
        async with anyio.create_task_group() as tg:
            tg.start_soon(cancelled_call)
            try:
                await _wait_for(started.is_set)
                await _cancel(session, request_id)
                await _wait_for(lambda: _log_count(caplog, "slow_tool cancelled") == 1)
                busy = await session.call_tool("slow_tool", {})
            finally:
                release.set()
        await _wait_for(finished.is_set)
        third = await session.call_tool("slow_tool", {})

    assert busy.isError
    assert re.search(_busy_pattern("slow_tool"), _text(busy))
    assert not third.isError
    assert _text(third) == "done"


@pytest.mark.asyncio
async def test_call_cancelled_while_waiting_skips_the_tool(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A call cancelled while waiting for the lock does not run the tool."""
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    monkeypatch.setattr(mcp_protocols, "LOCK_WAIT_SECONDS", 5)
    fastmcp, guarded = _server()
    started = threading.Event()
    release = threading.Event()
    runs: list[int] = []

    @guarded.tool()
    def slow_tool() -> str:
        runs.append(1)
        started.set()
        release.wait(timeout=WAIT)
        return "done"

    async def cancelled_call() -> None:
        with pytest.raises(McpError):
            await session.call_tool("slow_tool", {})

    async with create_connected_server_and_client_session(fastmcp) as session:
        await session.list_tools()
        async with anyio.create_task_group() as tg:
            tg.start_soon(session.call_tool, "slow_tool", {})
            try:
                await _wait_for(started.is_set)
                request_id = _next_request_id(session)
                tg.start_soon(cancelled_call)
                await _wait_for(
                    lambda: _log_count(caplog, "waiting for lock slow_tool") == 2
                )
                await _cancel(session, request_id)
                await _wait_for(lambda: _log_count(caplog, "slow_tool cancelled") == 1)
            finally:
                release.set()
            await _wait_for(
                lambda: (
                    _log_count(
                        caplog,
                        "slow_tool skipped: cancelled while waiting for lock slow_tool",
                    )
                    == 1
                )
            )

    assert runs == [1]
