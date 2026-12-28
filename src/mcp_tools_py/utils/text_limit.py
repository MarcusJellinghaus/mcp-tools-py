"""Text bounding — thin re-export shim.

All functionality is provided by mcp_coder_utils.text_limit. This repo's
defaults live in mcp_tools_py.utils.report_budget.bound_text.
"""

from mcp_coder_utils.text_limit import bound_text  # noqa: F401

__all__ = ["bound_text"]
