"""Ruff fix (modifies files) MCP tool registration."""

import logging
from typing import TYPE_CHECKING

from mcp_tools_py.code_checker_ruff.runners import run_ruff_fix_impl
from mcp_tools_py.log_utils import log_function_call
from mcp_tools_py.utils.project_config import resolve_target_directories
from mcp_tools_py.utils.target_paths import check_named_paths
from mcp_tools_py.utils.tool_wrapper import ToolFailure

if TYPE_CHECKING:
    from mcp_tools_py.checker_tools import CheckerTools
    from mcp_tools_py.utils.mcp_protocols import FastMCPProtocol

logger = logging.getLogger(__name__)


def register(mcp: "FastMCPProtocol", checker_tools: "CheckerTools") -> None:
    """Register the ruff fix (modifies files) tool."""
    context = checker_tools.context

    @mcp.tool()
    @log_function_call
    def run_ruff_fix(
        select: list[str] | None = None,
        target_directories: list[str] | None = None,
        extra_args: list[str] | None = None,
    ) -> str:
        """Run ruff check --fix on the project (MODIFIES FILES in-place).

        Only applies safe fixes by default. Pass ["--unsafe-fixes"] via
        extra_args to also apply unsafe fixes.

        Args:
            select: Override rule selection. Defaults to project config.
            target_directories: Directories to fix relative to project_dir.
                Auto-detected from pyproject.toml when None: source, test and
                `[tool.mcp-tools-py] script-directories` folders.
            extra_args: Additional ruff CLI flags. `--statistics` is rejected.

        Returns:
            Formatted fix report.

        Raises:
            ToolFailure: ruff could not run, or fixes were only partly done;
                the message then names the files fixes may have been applied to.
        """
        ruff_binary = context.tool_environment.binary("ruff")
        if not context.is_tool_available("ruff") or ruff_binary is None:
            raise ToolFailure(context.unavailable_message("ruff"))

        check_named_paths(
            str(context.project_dir), target_directories, "target_directories"
        )
        resolved = resolve_target_directories(
            str(context.project_dir), target_directories, "ruff"
        )
        if isinstance(resolved, str):
            raise ToolFailure(resolved)

        try:
            logger.info(
                "Starting ruff fix",
                extra={
                    "project_dir": str(context.project_dir),
                    "select": select,
                    "target_directories": resolved,
                    "extra_args": extra_args,
                },
            )

            output = run_ruff_fix_impl(
                ruff_binary=str(ruff_binary),
                project_dir=str(context.project_dir),
                target_directories=resolved,
                select=select,
                extra_args=extra_args,
                timeout_seconds=context.resolve_timeout("ruff"),
            )

            logger.info(
                "ruff fix completed",
                extra={"output_length": len(output)},
            )

            return output

        except ToolFailure:
            raise
        except Exception as e:
            error_msg = f"Unexpected error running ruff fix: {type(e).__name__}: {e}"
            logger.error(
                "ruff fix failed",
                extra={
                    "error": str(e),
                    "error_type": type(e).__name__,
                    "project_dir": str(context.project_dir),
                },
            )
            raise ToolFailure(error_msg) from e
