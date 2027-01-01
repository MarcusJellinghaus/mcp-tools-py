"""Bandit security MCP tool registration."""

import logging
from typing import TYPE_CHECKING

from mcp_tools_py.code_checker_bandit.reporting import format_bandit_report
from mcp_tools_py.code_checker_bandit.runners import run_bandit_check_impl
from mcp_tools_py.log_utils import log_function_call
from mcp_tools_py.utils.project_config import resolve_target_directories
from mcp_tools_py.utils.target_paths import check_named_paths
from mcp_tools_py.utils.tool_wrapper import ToolFailure

if TYPE_CHECKING:
    from mcp_tools_py.checker_tools import CheckerTools
    from mcp_tools_py.utils.mcp_protocols import FastMCPProtocol

logger = logging.getLogger(__name__)


def register(mcp: "FastMCPProtocol", checker_tools: "CheckerTools") -> None:
    """Register the bandit security checker tool."""
    context = checker_tools.context

    @mcp.tool()
    @log_function_call
    def run_bandit_check(
        target_directories: list[str] | None = None,
        extra_args: list[str] | None = None,
        max_issues: int = 1,
    ) -> str:
        """Run bandit security linter on the project code.

        Args:
            target_directories: Directories to analyze relative to project_dir.
                Auto-detected from pyproject.toml when None: source and test
                folders; `[tool.mcp-tools-py] script-directories` is not included.
            extra_args: Additional bandit CLI flags.
            max_issues: Number of issue types to show in detail (default: 1).
                Remaining issues shown as summary counts.
                0 = counts only: one line per rule with count and directory split, no file paths.

        Returns:
            Formatted bandit report.

        Raises:
            ToolFailure: the check could not run.
        """
        bandit_binary = context.tool_environment.binary("bandit")
        if not context.is_tool_available("bandit") or bandit_binary is None:
            raise ToolFailure(context.unavailable_message("bandit"))

        check_named_paths(
            str(context.project_dir), target_directories, "target_directories"
        )
        resolved = resolve_target_directories(
            str(context.project_dir), target_directories, "bandit"
        )
        if isinstance(resolved, str):
            raise ToolFailure(resolved)

        try:
            logger.info(
                "Starting bandit check",
                extra={
                    "project_dir": str(context.project_dir),
                    "target_directories": resolved,
                    "extra_args": extra_args,
                    "max_issues": max_issues,
                },
            )

            result = run_bandit_check_impl(
                bandit_binary=str(bandit_binary),
                project_dir=str(context.project_dir),
                target_directories=resolved,
                extra_args=extra_args,
                timeout_seconds=context.resolve_timeout("bandit"),
            )

            if result.error is not None:
                raise ToolFailure(f"bandit error: {result.error}")

            report = format_bandit_report(result.messages, result.errors, max_issues)

            logger.info(
                "bandit check completed",
                extra={"output_length": len(report) if report else 0},
            )

            return report or "No bandit security issues found."

        except ToolFailure:
            raise
        except Exception as e:
            error_msg = f"Unexpected error running bandit: {type(e).__name__}: {e}"
            logger.error(
                "bandit check failed",
                extra={
                    "error": str(e),
                    "error_type": type(e).__name__,
                    "project_dir": str(context.project_dir),
                },
            )
            raise ToolFailure(error_msg) from e
