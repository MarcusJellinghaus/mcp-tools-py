"""Test helpers that turn registered MCP tools into plain sync callables."""

import asyncio
import functools
import inspect
from collections.abc import Callable
from typing import Any
from unittest.mock import MagicMock


def sync_tool(fn: Callable[..., Any]) -> Callable[..., Any]:
    """Sync callable running coroutine function `fn` with asyncio.run; sync `fn` unchanged."""
    if not inspect.iscoroutinefunction(fn):
        return fn

    @functools.wraps(fn)
    def call(*args: Any, **kwargs: Any) -> Any:
        return asyncio.run(fn(*args, **kwargs))

    return call


def capture_tools(mock_mcp: MagicMock) -> dict[str, Callable[..., Any]]:
    """Make `mock_mcp.tool()` capture each registered tool, wrapped by sync_tool, by name.

    The returned dict is empty until tools are registered on `mock_mcp`.
    """
    tools: dict[str, Callable[..., Any]] = {}

    def capture(fn: Callable[..., Any]) -> Callable[..., Any]:
        tools[fn.__name__] = sync_tool(fn)
        return fn

    mock_mcp.tool.return_value = capture
    return tools


def tools_from_mock(mock_tool: MagicMock) -> dict[str, Callable[..., Any]]:
    """Registered tools by name from a mocked tool decorator's call_args_list, wrapped by sync_tool."""
    return {
        call.args[0].__name__: sync_tool(call.args[0])
        for call in mock_tool.call_args_list
    }
