"""Library source inspection tools for MCP server."""

from typing import TYPE_CHECKING

from mcp_tools_py.log_utils import log_function_call
from mcp_tools_py.utils.environment_info import STDERR_SNIPPET, run_probe
from mcp_tools_py.utils.tool_context import ToolContext
from mcp_tools_py.utils.tool_wrapper import ToolFailure

if TYPE_CHECKING:
    from mcp_tools_py.utils.mcp_protocols import FastMCPProtocol

# Timeout for one name resolution in the target environment.
SOURCE_TIMEOUT_SECONDS = 30

# Exit code of `probe.py source` when no source can be delivered; its stdout
# then carries the message. Mirrors probe.SOURCE_NOT_FOUND, which runs as a
# script under the target interpreter and is not imported here.
_SOURCE_NOT_FOUND = 3


def _get_library_source(import_path: str, max_lines: int, interpreter: str) -> str:
    """Retrieve source code for any importable Python symbol.

    The name is resolved by a child process running under `interpreter`, so
    that it resolves in the project's environment and nothing is imported
    into the server process.

    Args:
        import_path: Dotted import path (e.g. "os.path.join" or "json.JSONEncoder").
        max_lines: Maximum number of source lines to return. Must be >= 1.
        interpreter: Path to the Python interpreter to resolve the name in.

    Returns:
        Source code string, cut at `max_lines` with a note when longer.

    Raises:
        ToolFailure: `max_lines` is below 1, the module or attribute is not
            found, the symbol has no inspectable source, or the child process
            timed out, could not run or failed.
    """
    if max_lines < 1:
        raise ToolFailure(
            f"max_lines must be a positive integer (>= 1), got: {max_lines}"
        )

    result = run_probe(
        interpreter,
        "source",
        import_path,
        str(max_lines),
        timeout_seconds=SOURCE_TIMEOUT_SECONDS,
    )
    if result.timed_out:
        raise ToolFailure(
            f"Error: resolving '{import_path}' timed out after "
            f"{SOURCE_TIMEOUT_SECONDS} seconds"
        )
    if result.execution_error:
        raise ToolFailure(
            f"Error: could not run {interpreter}: {result.execution_error}"
        )
    if result.return_code == _SOURCE_NOT_FOUND:
        raise ToolFailure(result.stdout)
    if result.return_code != 0:
        detail = result.stderr.strip()[:STDERR_SNIPPET]
        raise ToolFailure(
            f"Error resolving '{import_path}' (exit {result.return_code}): {detail}"
        )
    return result.stdout


class InspectTools:
    """Registers library inspection tools on an MCP server."""

    def __init__(self, context: ToolContext) -> None:
        """Store the context whose environment Python names resolve in.

        Args:
            context: The project and environment the tools work in.
        """
        self._context = context

    def register(self, mcp: "FastMCPProtocol") -> None:
        """Register all inspection tools."""
        self._register_get_library_source(mcp)

    def _register_get_library_source(self, mcp: "FastMCPProtocol") -> None:
        """Register the get_library_source tool."""
        interpreter = str(self._context.environment.interpreter)

        @mcp.tool()
        @log_function_call
        def get_library_source(import_path: str, max_lines: int = 200) -> str:
            """Return the source code of any importable Python symbol.

            Resolves dotted import paths (e.g. "json.JSONEncoder",
            "os.path.join") in the project's configured Python environment
            and returns the source code. Useful for understanding library
            internals without leaving the editor.

            Args:
                import_path: Dotted Python import path to resolve.
                max_lines: Maximum source lines to return (default 200).

            Returns:
                The symbol's source, cut at `max_lines` with a note when longer.

            Raises:
                ToolFailure: `max_lines` below 1, module or attribute not found
                    (with the module's available symbols), no inspectable
                    source (built-in or C extension), or the Python
                    environment timed out, could not run or failed.
            """  # noqa: DOC502 - propagated from _get_library_source.
            return _get_library_source(import_path, max_lines, interpreter)
