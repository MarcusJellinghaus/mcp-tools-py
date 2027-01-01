"""Pylint MCP tool registration."""

import logging
from typing import TYPE_CHECKING

from mcp_tools_py.code_checker_pylint import get_pylint_prompt
from mcp_tools_py.log_utils import log_function_call
from mcp_tools_py.utils.project_config import resolve_target_directories
from mcp_tools_py.utils.target_paths import check_named_paths
from mcp_tools_py.utils.tool_wrapper import ToolFailure

if TYPE_CHECKING:
    from mcp_tools_py.checker_tools import CheckerTools
    from mcp_tools_py.utils.mcp_protocols import FastMCPProtocol

logger = logging.getLogger(__name__)


def register(mcp: "FastMCPProtocol", checker_tools: "CheckerTools") -> None:
    """Register the pylint checker tool."""
    context = checker_tools.context

    @mcp.tool()
    @log_function_call
    def run_pylint_check(
        extra_args: list[str] | None = None,
        target_directories: list[str] | None = None,
        max_issues: int = 1,
    ) -> str:
        """Run pylint on the project code and generate smart prompts for LLMs.

        Args:
            extra_args: Additional pylint arguments.
            target_directories: Directories to analyze relative to project_dir.
                Auto-detected from pyproject.toml when None: source, test and
                `[tool.mcp-tools-py] script-directories` folders.
            max_issues: Number of issue types to show in detail (default: 1). Remaining issues shown as summary counts.
                0 = counts only: one line per rule with count and directory split, no file paths.

        Returns:
            Formatted result.

        Raises:
            ToolFailure: the check could not run.
        """
        if not context.is_tool_available("pylint"):
            raise ToolFailure(context.unavailable_message("pylint"))

        check_named_paths(
            str(context.project_dir), target_directories, "target_directories"
        )
        resolved = resolve_target_directories(
            str(context.project_dir), target_directories, "pylint"
        )
        if isinstance(resolved, str):
            raise ToolFailure(resolved)

        try:
            resolved_timeout = context.resolve_timeout("pylint")
        except ValueError as exc:
            raise ToolFailure(f"Error: {exc}") from exc

        try:
            logger.info(
                "Starting pylint check",
                extra={
                    "project_dir": str(context.project_dir),
                    "extra_args": extra_args,
                    "target_directories": resolved,
                    "max_issues": max_issues,
                },
            )

            pylint_prompt, workers_note = get_pylint_prompt(
                str(context.project_dir),
                python_executable=str(context.environment.interpreter),
                extra_args=extra_args,
                target_directories=resolved,
                max_issues=max_issues,
                timeout_seconds=resolved_timeout,
            )

            result = checker_tools._format_pylint_result(pylint_prompt)
            if workers_note:
                result = f"{workers_note}\n\n{result}"

            logger.info(
                "Pylint check completed",
                extra={
                    "issues_found": pylint_prompt is not None,
                    "result_length": len(result),
                },
            )

            return result

        except ToolFailure:
            raise
        except Exception as e:
            logger.error(
                "Pylint check failed",
                extra={
                    "error": str(e),
                    "error_type": type(e).__name__,
                    "project_dir": str(context.project_dir),
                },
            )
            raise
