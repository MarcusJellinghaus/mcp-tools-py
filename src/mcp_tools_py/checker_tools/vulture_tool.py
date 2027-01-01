"""Vulture MCP tool registration."""

import logging
from typing import TYPE_CHECKING

from mcp_tools_py.code_checker_vulture import format_vulture_report
from mcp_tools_py.code_checker_vulture import run_vulture_check as run_vulture
from mcp_tools_py.log_utils import log_function_call
from mcp_tools_py.utils.project_config import resolve_target_directories
from mcp_tools_py.utils.target_paths import check_named_paths
from mcp_tools_py.utils.tool_wrapper import ToolFailure

if TYPE_CHECKING:
    from mcp_tools_py.checker_tools import CheckerTools
    from mcp_tools_py.utils.mcp_protocols import FastMCPProtocol

logger = logging.getLogger(__name__)


def register(mcp: "FastMCPProtocol", checker_tools: "CheckerTools") -> None:
    """Register the vulture dead-code checker tool."""
    context = checker_tools.context

    @mcp.tool()
    @log_function_call
    def run_vulture_check(
        target_directories: list[str] | None = None,
        min_confidence: int = 60,
        extra_args: list[str] | None = None,
        max_issues: int = 1,
    ) -> str:
        """Run vulture on the project to find unused code.

        Args:
            target_directories: Directories to scan relative to project_dir.
                Auto-detected from pyproject.toml when None: source and test
                folders; `[tool.mcp-tools-py] script-directories` is not included.
            extra_args: Additional vulture arguments.
            min_confidence: Minimum confidence for reporting (default: 60).
            max_issues: Number of kinds (unused function, unused import, ...)
                to show in detail (default: 1). Remaining kinds shown as
                summary counts. 0 = counts only: one line per kind with count
                and directory split, no file paths.

        Returns:
            Formatted vulture report. Output vulture prints that is not a
            finding (e.g. --make-whitelist) is returned as-is.

        Raises:
            ToolFailure: the check could not run.
        """
        vulture_binary = context.tool_environment.binary("vulture")
        if not context.is_tool_available("vulture") or vulture_binary is None:
            raise ToolFailure(context.unavailable_message("vulture"))

        check_named_paths(
            str(context.project_dir), target_directories, "target_directories"
        )
        resolved = resolve_target_directories(
            str(context.project_dir), target_directories, "vulture"
        )
        if isinstance(resolved, str):
            raise ToolFailure(resolved)

        try:
            logger.info(
                "Starting vulture check",
                extra={
                    "project_dir": str(context.project_dir),
                    "target_directories": resolved,
                    "min_confidence": min_confidence,
                    "extra_args": extra_args,
                },
            )

            project_dir = context.project_dir
            whitelist_path = project_dir / context.vulture_whitelist
            whitelist = str(whitelist_path) if whitelist_path.exists() else None

            result = run_vulture(
                vulture_binary=str(vulture_binary),
                project_dir=str(project_dir),
                target_directories=resolved,
                min_confidence=min_confidence,
                extra_args=extra_args,
                whitelist_path=whitelist,
                timeout_seconds=context.resolve_timeout("vulture"),
            )
            output = format_vulture_report(result, max_issues=max_issues)
            # Exit 2 means vulture refused its arguments; exit 1 (a file it
            # could not parse) and 3 (dead code found) are normal results.
            if result.error is not None or result.return_code == 2:
                raise ToolFailure(output)

            logger.info(
                "vulture check completed",
                extra={
                    "issues_found": len(result.messages),
                    "output_length": len(output),
                },
            )

            return output

        except ToolFailure:
            raise
        except Exception as e:
            error_msg = f"Unexpected error running vulture: {type(e).__name__}: {e}"
            logger.error(
                "vulture check failed",
                extra={
                    "error": str(e),
                    "error_type": type(e).__name__,
                    "project_dir": str(context.project_dir),
                },
            )
            raise ToolFailure(error_msg) from e
