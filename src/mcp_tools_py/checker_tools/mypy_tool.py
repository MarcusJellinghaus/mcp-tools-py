"""Mypy MCP tool registration."""

import logging
from typing import TYPE_CHECKING

from mcp_tools_py.code_checker_mypy import get_mypy_prompt
from mcp_tools_py.code_checker_mypy.reporting import MYPY_SUCCESS_TEXT
from mcp_tools_py.log_utils import log_function_call
from mcp_tools_py.utils.project_config import resolve_target_directories
from mcp_tools_py.utils.target_paths import check_named_paths
from mcp_tools_py.utils.tool_wrapper import ToolFailure

if TYPE_CHECKING:
    from mcp_tools_py.checker_tools import CheckerTools
    from mcp_tools_py.utils.mcp_protocols import FastMCPProtocol

logger = logging.getLogger(__name__)


def register(mcp: "FastMCPProtocol", checker_tools: "CheckerTools") -> None:
    """Register the mypy checker tool."""
    context = checker_tools.context

    @mcp.tool()
    @log_function_call
    def run_mypy_check(
        disable_error_codes: list[str] | None = None,
        target_directories: list[str] | None = None,
        follow_imports: str | None = None,
        cache_dir: str | None = None,
        timeout_seconds: int | None = None,
        max_issues: int = 3,
    ) -> str:
        """Run mypy type checking on the project code.

        mypy reads the project's `[tool.mypy]` configuration; the server adds only
        output-formatting flags, unless you pass `follow_imports`, `cache_dir` or
        `disable_error_codes`. A project with no mypy config of its own has no
        floor: with nothing in scope it runs at mypy's defaults and reports
        "passed" having checked very little; with a parent directory's config
        (mypy 1.15 and later) or a user-level `~/.config/mypy/config` or
        `~/.mypy.ini` in scope it can report errors the project never asked for.

        Args:
            disable_error_codes: Optional list of mypy error codes to ignore.
                Nothing is sent by default; supplying codes ignores them for this
                call and splits the mypy cache.
                Common codes to disable:
                - 'import': Import-related errors
                - 'arg-type': Argument type mismatches
                - 'no-untyped-def': Missing type annotations
                - 'attr-defined': Attribute not defined errors
                - 'var-annotated': Missing variable annotations
            target_directories: Optional list of directories to check relative to project_dir.
                Auto-detected from pyproject.toml when None: source, test and
                `[tool.mcp-tools-py] script-directories` folders. For example:
                ["src"] (source only), ["src", "tests"] (both),
                ["mypackage"] (custom package), ["."] (entire project).
            follow_imports: How to handle imports during type checking. Nothing is
                sent by default and the project's `[tool.mypy]` decides; supplying a
                value overrides it for this call and splits the mypy cache.
                Options:
                - 'normal': Follow and type check imported modules
                - 'silent': Follow imports but suppress errors in imported modules
                - 'skip': Don't follow imports, only check specified files
                - 'error': Error if imports cannot be followed
            cache_dir: Optional custom cache directory for incremental checking.
                Mypy uses caching to speed up subsequent runs. Nothing is sent by
                default. Precedence: this argument, then `MYPY_CACHE_DIR` in the
                environment, then the project's `[tool.mypy] cache_dir`, then
                mypy's own `.mypy_cache`.
            timeout_seconds: Maximum seconds to wait for mypy. Overrides the
                configured limit for this call. Must be a positive integer.
                Defaults to `[tool.mcp-tools-py]` config, then `--check-timeout`,
                then 120.
            max_issues: Number of error codes shown in detail (10 location rows each).
                Default 3. 0 = counts only: one line per code
                with count and directory split, no file paths. Remaining codes get one
                summary line each. When mypy exits with code 2, the code holding the
                last error is also shown in detail without counting against
                max_issues, including with max_issues=0.

        Returns:
            Formatted result.

        Raises:
            ToolFailure: the check could not run.
        """
        if not context.is_tool_available("mypy"):
            raise ToolFailure(context.unavailable_message("mypy"))

        check_named_paths(
            str(context.project_dir), target_directories, "target_directories"
        )
        resolved = resolve_target_directories(
            str(context.project_dir), target_directories, "mypy"
        )
        if isinstance(resolved, str):
            raise ToolFailure(resolved)

        try:
            resolved_timeout = context.resolve_timeout("mypy", timeout_seconds)
        except ValueError as exc:
            raise ToolFailure(f"Error: {exc}") from exc

        try:
            logger.info(
                "Starting mypy check",
                extra={
                    "project_dir": str(context.project_dir),
                    "disable_error_codes": disable_error_codes,
                    "target_directories": resolved,
                    "max_issues": max_issues,
                },
            )

            # Run mypy check
            mypy_prompt = get_mypy_prompt(
                str(context.project_dir),
                python_executable=str(context.environment.interpreter),
                disable_error_codes=disable_error_codes,
                target_directories=resolved,
                follow_imports=follow_imports,
                cache_dir=cache_dir,
                timeout_seconds=resolved_timeout,
                max_issues=max_issues,
            )

            # Format result
            result = checker_tools._format_mypy_result(mypy_prompt)

            logger.info(
                "Mypy check completed",
                extra={
                    "issues_found": mypy_prompt is not None
                    and not mypy_prompt.startswith(MYPY_SUCCESS_TEXT),
                    "result_length": len(result),
                },
            )

            return result

        except ToolFailure:
            raise
        except Exception as e:
            logger.error(
                "Mypy check failed",
                extra={
                    "error": str(e),
                    "error_type": type(e).__name__,
                    "project_dir": str(context.project_dir),
                },
            )
            raise
