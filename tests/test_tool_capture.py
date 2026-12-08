"""Tests for the tool capture helpers in tests/_tool_capture.py."""

import inspect
from unittest.mock import MagicMock

from tests._tool_capture import capture_tools, sync_tool, tools_from_mock


async def add(a: int, b: int = 1) -> int:
    """Add two numbers."""
    return a + b


def plain(x: int) -> int:
    """Return x unchanged."""
    return x


def test_sync_tool_runs_coroutine_function_and_keeps_metadata() -> None:
    """A coroutine function becomes a sync callable with the same name, doc and signature."""
    wrapped = sync_tool(add)

    assert wrapped(2, b=3) == 5
    assert wrapped.__name__ == "add"
    assert wrapped.__doc__ == add.__doc__
    assert inspect.signature(wrapped) == inspect.signature(add)
    assert not inspect.iscoroutinefunction(wrapped)


def test_sync_tool_returns_sync_function_unchanged() -> None:
    """A sync function is passed through as the same object."""
    assert sync_tool(plain) is plain


def test_capture_tools_fills_dict_with_sync_callables() -> None:
    """The mocked decorator returns the tool unchanged and records a sync callable."""
    mock_mcp = MagicMock()
    tools = capture_tools(mock_mcp)

    assert mock_mcp.tool()(add) is add
    assert tools["add"](4) == 5


def test_tools_from_mock_maps_names_to_sync_callables() -> None:
    """Tools passed to a mocked decorator are returned by name as sync callables."""
    mock_tool = MagicMock()
    mock_tool(add)
    mock_tool(plain)

    tools = tools_from_mock(mock_tool)

    assert tools["add"](1, 1) == 2
    assert tools["plain"] is plain
