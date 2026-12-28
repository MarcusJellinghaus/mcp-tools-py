"""Tach architecture-boundary MCP tool registration."""

import logging
from typing import TYPE_CHECKING

from mcp_tools_py.code_checker_tach import format_tach_report
from mcp_tools_py.code_checker_tach import run_tach_check as run_tach
from mcp_tools_py.log_utils import log_function_call
from mcp_tools_py.utils.tool_wrapper import ToolFailure

if TYPE_CHECKING:
    from mcp_tools_py.checker_tools import CheckerTools
    from mcp_tools_py.utils.mcp_protocols import FastMCPProtocol

logger = logging.getLogger(__name__)


def register(mcp: "FastMCPProtocol", checker_tools: "CheckerTools") -> None:
    """Register the tach architecture boundary checker tool."""
    context = checker_tools.context

    @mcp.tool()
    @log_function_call
    def run_tach_check(max_issues: int = 1) -> str:
        """Run tach check on the project to validate architectural boundaries.

        Args:
            max_issues: Number of rules (kind + module pair, errors first) to
                show in detail (default: 1). Remaining rules shown as summary
                counts. 0 = counts only: one line per rule with count and
                directory split, no file paths.

        Returns:
            A status line saying whether `tach check` passed or failed, by its
            exit code, then the grouped report. Output tach prints that is not
            its JSON follows the status line as-is.

        Raises:
            ToolFailure: the check could not run.
        """
        tach_binary = context.tool_environment.binary("tach")
        if not context.is_tool_available("tach") or tach_binary is None:
            raise ToolFailure(context.unavailable_message("tach"))

        try:
            logger.info(
                "Starting tach check",
                extra={"project_dir": str(context.project_dir)},
            )
            result = run_tach(
                tach_binary=str(tach_binary),
                project_dir=str(context.project_dir),
                timeout_seconds=context.resolve_timeout("tach"),
            )
            if result.error is not None:
                raise ToolFailure(result.error)
            output = format_tach_report(result, max_issues=max_issues)
            # Diagnostics, files tach could not parse included, arrive as its
            # JSON; a failed run without that JSON is a config error or a crash.
            if result.return_code != 0 and not result.diagnostics:
                raise ToolFailure(output)
            logger.info(
                "tach check completed",
                extra={
                    "issues_found": len(result.diagnostics),
                    "output_length": len(output),
                },
            )
            return output

        except ToolFailure:
            raise
        except Exception as e:
            error_msg = f"Unexpected error running tach: {type(e).__name__}: {e}"
            logger.error(
                "tach check failed",
                extra={
                    "error": str(e),
                    "error_type": type(e).__name__,
                    "project_dir": str(context.project_dir),
                },
            )
            raise ToolFailure(error_msg) from e
