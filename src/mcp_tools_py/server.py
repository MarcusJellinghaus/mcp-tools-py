"""MCP server implementation for code checking and formatting tools."""

import logging
import platform
import re
import sys
from pathlib import Path

from mcp_tools_py.checker_tools import CheckerTools
from mcp_tools_py.formatter import FormatterTools
from mcp_tools_py.inspect_library import InspectTools
from mcp_tools_py.library_search import LibrarySearchTools
from mcp_tools_py.log_utils import log_function_call
from mcp_tools_py.refactoring import RefactoringTools
from mcp_tools_py.utility_tools import UtilityTools
from mcp_tools_py.utils.mcp_protocols import FastMCPProtocol, GuardedMCP
from mcp_tools_py.utils.project_config import resolve_test_paths
from mcp_tools_py.utils.python_environment import PythonEnvironment
from mcp_tools_py.utils.subprocess_runner import execute_command
from mcp_tools_py.utils.tool_context import CONSOLE_SCRIPT_TOOLS, ToolContext

# Initialize logger
logger = logging.getLogger(__name__)

# Prints the interpreter's version as "X.Y.Z".
_VERSION_CODE = "import sys; print('.'.join(map(str, sys.version_info[:3])))"
# Kept short: the lookup runs on the startup path, before the server answers.
_VERSION_TIMEOUT_SECONDS = 2


def _pyvenv_version(interpreter: Path) -> str | None:
    """Read the Python version from the venv's `pyvenv.cfg`.

    Args:
        interpreter: Interpreter inside a venv (`<venv>/Scripts/python.exe` or
            `<venv>/bin/python`).

    Returns:
        The "X.Y.Z" version from `version_info`, else from `version`, or None
        when the file is missing, unreadable or holds neither key.
    """
    try:
        text = (interpreter.parent.parent / "pyvenv.cfg").read_text("utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    for key in ("version_info", "version"):
        match = re.search(rf"^\s*{key}\s*=\s*(\d+\.\d+\.\d+)", text, re.MULTILINE)
        if match:
            return match.group(1)
    return None


def _python_version(interpreter: Path) -> tuple[str | None, str | None]:
    """Find the Python version of `interpreter`, cheapest lookup first.

    The server's own interpreter is answered in-process, a venv from its
    `pyvenv.cfg`, anything else by starting the interpreter in isolated mode
    (`-I`) so project files cannot shadow modules.

    Args:
        interpreter: Path to the Python interpreter.

    Returns:
        `(version, source)` with source `"sys.executable"`, `"pyvenv.cfg"` or
        `"subprocess"`; `(None, None)` with a warning logged when every lookup
        fails.
    """
    if interpreter == Path(sys.executable):
        return platform.python_version(), "sys.executable"
    version = _pyvenv_version(interpreter)
    if version:
        return version, "pyvenv.cfg"
    # A timeout or launch failure comes back as return_code 1 with empty stdout.
    result = execute_command(
        [str(interpreter), "-I", "-c", _VERSION_CODE],
        timeout_seconds=_VERSION_TIMEOUT_SECONDS,
    )
    out = result.stdout.strip()
    if result.return_code == 0 and re.fullmatch(r"\d+\.\d+\.\d+", out):
        return out, "subprocess"
    logger.warning("Could not determine the Python version of %s", interpreter)
    return None, None


def log_environment(context: ToolContext) -> None:
    """Log the resolved Python environments and test folders once at startup.

    Never raises for a lookup failure: a version or test folder that cannot be
    determined is logged as a warning and recorded as None, so the server keeps
    starting.  Kept out of `ToolServer` so that constructing a server does no IO.

    Args:
        context: The server's tool context.
    """
    env, tool_env = context.environment, context.tool_environment
    version, version_source = _python_version(env.interpreter)
    tool_version, _ = _python_version(tool_env.interpreter)
    folders: list[str] | None
    note: str | None
    try:
        folders, note = resolve_test_paths(
            str(context.project_dir), context.test_folder
        )
    except (ValueError, OSError) as exc:
        logger.warning("Could not resolve the test folders: %s", exc)
        folders, note = None, None
    logger.info(
        "Python environment",
        extra={
            "python_executable": str(env.interpreter),
            "python_source": env.source,
            "python_via_path": env.via_path,
            "python_version": version,
            "python_version_source": version_source,
            "tool_env": str(tool_env.interpreter),
            "tool_python_version": tool_version,
            "test_folders": folders,
            "test_folders_note": note,
        },
    )


class ToolServer:
    """MCP server for code checking and formatting tools."""

    def __init__(
        self,
        project_dir: Path,
        python_executable: str | None = None,
        venv_path: str | None = None,
        test_folder: str | None = None,
        keep_temp_files: bool = False,
        refactoring_timeout: int = 120,
        vulture_whitelist: str = "vulture_whitelist.py",
        check_timeout: int | None = None,
    ) -> None:
        """Initialize the server with the project directory and Python configuration.

        Args:
            project_dir: Path to the project directory to check
            python_executable: Optional path to the Python interpreter of the project's environment. The checkers run in it and library/symbol lookups resolve against it, so it must be the environment holding the project's dependencies. The console-script tools black, isort, ruff, bandit, vulture, tach and lint-imports come from mcp-tools-py's own environment instead. If None, defaults to sys.executable.
            venv_path: Deprecated, use python_executable instead. Optional path to a virtual environment. When specified, the Python executable from this venv is used instead of python_executable, which is now its only effect: it no longer locates the tools.
            test_folder: Path to the test folder (relative to project_dir). Overrides `testpaths`. Defaults to the pytest config's `testpaths` (`pyproject.toml` or `pytest.toml`), then 'tests'.
            keep_temp_files: Whether to keep temporary files after test execution. Useful for debugging when tests fail.
            refactoring_timeout: Timeout in seconds for rope refactoring operations.
            vulture_whitelist: Filename for vulture whitelist file. Defaults to 'vulture_whitelist.py'.
            check_timeout: Server-level timeout in seconds for checker and formatter subprocesses. If None, per-tool configuration or the built-in defaults apply.
        """
        self.project_dir = project_dir

        # Import FastMCP
        from mcp.server.fastmcp import FastMCP
        from mcp.server.fastmcp.exceptions import ToolError

        self.mcp: FastMCPProtocol = FastMCP("MCP Tools Service")
        self.environment = PythonEnvironment.resolve(python_executable, venv_path)
        self.context = ToolContext(
            project_dir=project_dir,
            environment=self.environment,
            test_folder=test_folder,
            keep_temp_files=keep_temp_files,
            vulture_whitelist=vulture_whitelist,
            check_timeout=check_timeout,
        )
        self._warn_missing_console_scripts()
        guarded = GuardedMCP(self.mcp, error_class=ToolError)
        CheckerTools(self.context).register(guarded)
        FormatterTools(self.context).register(guarded)
        RefactoringTools(self.context, timeout=refactoring_timeout).register(guarded)
        UtilityTools(self.context).register(guarded)
        InspectTools(self.context).register(guarded)
        LibrarySearchTools(self.context).register(guarded)

    def _warn_missing_console_scripts(self) -> None:
        """Warn at startup about console scripts missing from the tool env.

        Stores nothing: availability is answered at use time by the context.
        The four `python -m` tools are left to the lazy probe.
        """
        for key in sorted(CONSOLE_SCRIPT_TOOLS):
            if self.context.tool_environment.binary(key) is None:
                logger.warning("%s", self.context.unavailable_message(key))

    @log_function_call
    def run(self) -> None:
        """Run the MCP server."""
        logger.info("Starting MCP server")
        self.mcp.run()


@log_function_call
def create_server(
    project_dir: Path,
    python_executable: str | None = None,
    venv_path: str | None = None,
    test_folder: str | None = None,
    keep_temp_files: bool = False,
    refactoring_timeout: int = 120,
    vulture_whitelist: str = "vulture_whitelist.py",
    check_timeout: int | None = None,
) -> ToolServer:
    """Create a new ToolServer instance.

    Args:
        project_dir: Path to the project directory to check
        python_executable: Optional path to the Python interpreter of the project's environment. The checkers run in it and library/symbol lookups resolve against it, so it must be the environment holding the project's dependencies. The console-script tools black, isort, ruff, bandit, vulture, tach and lint-imports come from mcp-tools-py's own environment instead. If None, defaults to sys.executable.
        venv_path: Deprecated, use python_executable instead. Optional path to a virtual environment. When specified, the Python executable from this venv is used instead of python_executable, which is now its only effect: it no longer locates the tools.
        test_folder: Path to the test folder (relative to project_dir). Overrides `testpaths`. Defaults to the pytest config's `testpaths` (`pyproject.toml` or `pytest.toml`), then 'tests'.
        keep_temp_files: Whether to keep temporary files after test execution. Useful for debugging when tests fail.
        refactoring_timeout: Timeout in seconds for rope refactoring operations.
        vulture_whitelist: Filename for vulture whitelist file. Defaults to 'vulture_whitelist.py'.
        check_timeout: Server-level timeout in seconds for checker and formatter subprocesses. If None, per-tool configuration or the built-in defaults apply.

    Returns:
        A new ToolServer instance
    """
    return ToolServer(
        project_dir,
        python_executable=python_executable,
        venv_path=venv_path,
        test_folder=test_folder,
        keep_temp_files=keep_temp_files,
        refactoring_timeout=refactoring_timeout,
        vulture_whitelist=vulture_whitelist,
        check_timeout=check_timeout,
    )
