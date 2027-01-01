"""Call a tool of a real ToolServer through an in-memory MCP client session."""

from pathlib import Path
from typing import Any

from mcp import types
from mcp.server.fastmcp import FastMCP
from mcp.shared.memory import create_connected_server_and_client_session

from mcp_tools_py.server import create_server


def result_text(result: types.CallToolResult) -> str:
    """The text of the first content item of `result`."""
    content = result.content[0]
    assert isinstance(content, types.TextContent)
    return content.text


async def call_tool(
    project_dir: Path, name: str, args: dict[str, Any]
) -> tuple[bool, str]:
    """Call `name` on a real ToolServer through an in-memory client session.

    Args:
        project_dir: Project directory the server is created for.
        name: Tool to call.
        args: Arguments of the call.

    Returns:
        `(is_error, text)`: the reply's `isError` flag and its first text item.
    """
    mcp = create_server(project_dir).mcp
    assert isinstance(mcp, FastMCP)
    async with create_connected_server_and_client_session(mcp) as session:
        result = await session.call_tool(name, args)
    return bool(result.isError), result_text(result)
