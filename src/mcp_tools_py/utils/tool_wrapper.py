"""Tool failures and the tool call wrapper — thin re-export shim.

All functionality is provided by mcp_coder_utils.tool_wrapper.
"""

from mcp_coder_utils.tool_wrapper import ToolFailure, wrap_tool  # noqa: F401

__all__ = ["ToolFailure", "wrap_tool"]
