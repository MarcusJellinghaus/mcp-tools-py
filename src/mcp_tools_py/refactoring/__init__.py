"""Python refactoring tools powered by rope and jedi."""

from typing import TYPE_CHECKING

from mcp_tools_py.log_utils import log_function_call
from mcp_tools_py.refactoring.jedi_tools import find_references as jedi_find_references
from mcp_tools_py.refactoring.jedi_tools import list_symbols as jedi_list_symbols
from mcp_tools_py.refactoring.move_module import move_module as rope_move_module
from mcp_tools_py.refactoring.move_symbol import move_symbol as rope_move_symbol
from mcp_tools_py.refactoring.rename_symbol import rename_symbol as rope_rename_symbol
from mcp_tools_py.utils.tool_context import ToolContext

if TYPE_CHECKING:
    from mcp_tools_py.utils.mcp_protocols import FastMCPProtocol


class RefactoringTools:
    """Registers refactoring tools on an MCP server."""

    def __init__(self, context: ToolContext, timeout: int = 120) -> None:
        """Store the context the tools run against.

        Args:
            context: The project and environment the tools work in.
            timeout: Timeout in seconds for rope refactoring subprocesses.
                A rope concern rather than a project or environment one, so
                it stays out of the context.
        """
        self._context = context
        self._timeout = timeout

    def register(self, mcp: "FastMCPProtocol") -> None:
        """Register all refactoring tools."""
        self._register_jedi_tools(mcp)
        self._register_rope_tools(mcp)

    def _register_jedi_tools(self, mcp: "FastMCPProtocol") -> None:
        """Register jedi-based symbol discovery tools."""
        project_dir = self._context.project_dir
        interpreter = str(self._context.environment.interpreter)

        @mcp.tool()
        @log_function_call
        def list_symbols(file: str) -> str:
            """List all top-level symbols (functions, classes, variables) in a Python file.

            Args:
                file: File path relative to project root.

            Returns:
                Formatted listing of top-level symbols, or "No symbols found"
                for a module without any.

            Raises:
                ToolFailure: file not found, the Python environment cannot be
                    used, or jedi failed to analyse the file.
            """  # noqa: DOC502 - propagated from jedi_list_symbols.
            return jedi_list_symbols(project_dir, file, interpreter)

        @mcp.tool()
        @log_function_call
        def find_references(file: str, symbol_name: str) -> str:
            """Find all references to a symbol across the project.

            Args:
                file: File path relative to project root.
                symbol_name: Name of the top-level symbol to find.

            Returns:
                Formatted listing of references, or "No references found"
                when jedi reports none.

            Raises:
                ToolFailure: file not found, symbol not found, the Python
                    environment cannot be used, or jedi failed while finding
                    references.
            """  # noqa: DOC502 - propagated from jedi_find_references.
            return jedi_find_references(project_dir, file, symbol_name, interpreter)

    def _register_rope_tools(self, mcp: "FastMCPProtocol") -> None:
        """Register rope-based refactoring tools.

        Rope operations run in isolated subprocesses via rope_cli.py,
        using the same pattern as pytest/pylint/mypy runners: a timeout
        can kill a subprocess (a thread cannot be killed), and rope's
        project state stays out of the server process.
        """
        project_dir = self._context.project_dir
        timeout = self._timeout

        @mcp.tool()
        @log_function_call
        def move_symbol(
            source_file: str,
            symbol_names: list[str],
            dest_file: str,
            dry_run: bool = False,
            timeout_seconds: int | None = None,
        ) -> str:
            """Move top-level functions, classes, or variables to another module.

            Updates all imports project-wide. Auto-creates destination file and
            missing __init__.py files if needed. String literals that refer to
            moved names, such as `@patch("pkg.mod.name")`, are listed but not
            rewritten. `patch.object(mod, "name")` and strings that go through
            a re-exporting module aren't detected.

            Args:
                source_file: Source file path relative to project root.
                symbol_names: Names of top-level symbols to move.
                dest_file: Destination file path relative to project root.
                dry_run: Preview changes without applying (default: False).
                timeout_seconds: Maximum seconds to wait for rope. Overrides
                    the server default for this call. MCP clients may time
                    out earlier than the server.

            Returns:
                Formatted summary of changes (or planned changes for dry-run).

            Raises:
                ToolFailure: the move was not carried out: source file not
                    found, symbol not found, name collision, rope failed or
                    timed out. After a failure mid-way the message lists the
                    symbols moved and not moved.
            """  # noqa: DOC502 - propagated from rope_move_symbol.
            resolved = timeout_seconds if timeout_seconds is not None else timeout
            return rope_move_symbol(
                project_dir,
                source_file,
                symbol_names,
                dest_file,
                dry_run,
                timeout=resolved,
            )

        @mcp.tool()
        @log_function_call
        def rename_symbol(
            file: str,
            symbol_name: str,
            new_name: str,
            dry_run: bool = False,
        ) -> str:
            """Rename a module-level symbol and update all references project-wide.

            Args:
                file: File path relative to project root.
                symbol_name: Current name of the symbol.
                new_name: New name for the symbol.
                dry_run: Preview changes without applying (default: False).

            Returns:
                Formatted summary of changes (or planned changes for dry-run).

            Raises:
                ToolFailure: the rename was not carried out: file not found,
                    symbol not found, rope failed or timed out.
            """  # noqa: DOC502 - propagated from rope_rename_symbol.
            return rope_rename_symbol(
                project_dir,
                file,
                symbol_name,
                new_name,
                dry_run,
                timeout=timeout,
            )

        @mcp.tool()
        @log_function_call
        def move_module(
            source_module: str,
            dest_package: str,
            dry_run: bool = False,
        ) -> str:
            """Move an entire module inside a new package. Updates all references.

            Args:
                source_module: Source module path relative to project root.
                dest_package: Destination package path relative to project root.
                dry_run: Preview changes without applying (default: False).

            Returns:
                Formatted summary of changes (or planned changes for dry-run).

            Raises:
                ToolFailure: the module was not moved: file not found, file
                    untracked in a git repo, rope failed or timed out, or
                    the file stayed in place.
            """  # noqa: DOC502 - propagated from rope_move_module.
            return rope_move_module(
                project_dir,
                source_module,
                dest_package,
                dry_run,
                timeout=timeout,
            )
