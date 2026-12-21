"""Everything a tool registrar needs, and nothing about the server.

Layer 1 and 2 of the environment model, seen from a registrar: the values a
tool needs to build its command line, plus the questions it asks about its
own environment — is this tool there, what do I say when it is not, and is a
distribution it needs (pytest-json-report, pytest-cov) installed, answered by
`is_distribution_available`.

Which environment answers depends on the tool.  The seven console-script tools
are mcp-tools-py's own dependencies and are answered from `tool_environment`;
the four `python -m` tools must import the project's dependencies and are
answered from `environment`, the interpreter `--python-executable` names.
"""

import logging
from dataclasses import dataclass, field
from pathlib import Path

from mcp_tools_py.utils.environment_info import (
    TOOL_MODULES,
    TOOL_PACKAGES,
    EnvironmentInfo,
    get_environment_info,
)
from mcp_tools_py.utils.project_config import ToolName, get_check_timeout
from mcp_tools_py.utils.python_environment import PythonEnvironment

logger = logging.getLogger(__name__)

# Tools that are only ever run through their console script.  Derived from
# `TOOL_MODULES` rather than restated: the probe is asked about module names
# and so cannot answer for one of these.
CONSOLE_SCRIPT_TOOLS: frozenset[str] = frozenset(
    key for key, module in TOOL_MODULES.items() if module is None
)


def distribution_available(info: EnvironmentInfo, name: str) -> bool:
    """Check whether the probed environment has distribution `name` installed.

    Args:
        info: The environment probe's result.
        name: Distribution name, compared exactly against the probe's keys,
            which are lowercased but not PEP 503 normalised.

    Returns:
        True if the distribution is installed, or if the probe failed: a probe
        that could not be trusted fails open.
    """
    return info.error is not None or name in info.distributions


@dataclass(frozen=True)
class ToolContext:
    """Everything a tool registrar needs, and nothing about the server.

    Attributes:
        project_dir: Path to the project the tools run against.
        environment: The project's Python environment, named by
            `--python-executable`.  pytest, pylint, mypy and deptry run in it, and
            Python names resolve against it.
        test_folder: Path to the test folder, relative to `project_dir`.
            Overrides `testpaths`.  None defaults to the pytest config's
            `testpaths` (`pyproject.toml` or `pytest.toml`), then 'tests'.
        keep_temp_files: Whether to keep temporary files after a test run.
        vulture_whitelist: Filename of the vulture whitelist.
        check_timeout: Server-level subprocess timeout in seconds, if any.
        tool_environment: The environment mcp-tools-py itself runs in, holding
            its console-script dependencies.  black, isort, ruff, bandit,
            vulture, tach and lint-imports run from it.  Defaults to
            `sys.executable`'s environment; not configurable from the CLI.
        toolkit_default_timeout: Default subprocess timeout in seconds that a
            PythonToolkit action uses in place of the built-in default.
            Consulted only when `check_timeout` is None, so pyproject.toml
            keys and `--check-timeout` still win over it.
    """

    project_dir: Path
    environment: PythonEnvironment
    test_folder: str | None = None
    keep_temp_files: bool = False
    vulture_whitelist: str = "vulture_whitelist.py"
    check_timeout: int | None = None
    tool_environment: PythonEnvironment = field(
        default_factory=PythonEnvironment.resolve
    )
    toolkit_default_timeout: int | None = None

    def is_tool_available(self, tool_name: str) -> bool:
        """Check whether `tool_name` can be run in this environment.

        A console-script-only tool is answered from the filesystem; the probe
        cannot answer for one, because it is asked about module names.  All
        seven are looked for in `tool_environment`, since mcp-tools-py depends
        on them.  Every other tool is answered from the one-shot environment
        probe, which fails open: a probe that could not be trusted reports the
        tool available so the call proceeds and surfaces the real error.

        Args:
            tool_name: Tool key to look up.

        Returns:
            True if the tool is available.
        """
        if tool_name in CONSOLE_SCRIPT_TOOLS:
            available = self.tool_environment.binary(tool_name) is not None
            if not available:
                logger.warning("%s", self.unavailable_message(tool_name))
            return available

        info = get_environment_info(str(self.environment.interpreter))
        if info.error:
            logger.warning(
                "cannot describe the environment at %s: %s. Assuming %s is available.",
                self.environment.interpreter,
                info.error,
                tool_name,
            )
            return True

        # `importable` is keyed by module name, not by tool key.
        module = TOOL_MODULES.get(tool_name)
        available = module is not None and info.importable.get(module, False)
        if not available:
            logger.warning("%s", self.unavailable_message(tool_name))
        return available

    def is_distribution_available(self, name: str) -> bool:
        """Check whether distribution `name` is installed in `environment`.

        Answered from the one-shot environment probe, which fails open: a probe
        that could not be trusted reports the distribution available.

        Args:
            name: Distribution name, compared exactly against the probe's
                lowercased (not PEP 503 normalised) keys.

        Returns:
            True if the distribution is installed or the probe failed.
        """
        info = get_environment_info(str(self.environment.interpreter))
        return distribution_available(info, name)

    def unavailable_message(self, tool_name: str) -> str:
        """Build the standard "tool not available" message for `tool_name`.

        Args:
            tool_name: Tool key that could not be run.

        Returns:
            A message naming the location searched.  All seven console-script
            tools name the tool env and say mcp-tools-py's own install is
            incomplete.  The distribution to install comes from
            `TOOL_PACKAGES`, which maps a key to its distribution when the two
            differ (import-linter provides `lint-imports`).  For a `python -m`
            tool the probe adds the Python version and, when the distribution
            is installed but the module will not import, says so — a broken
            install rather than a missing one.
        """
        name = TOOL_PACKAGES.get(tool_name, tool_name)
        if tool_name in CONSOLE_SCRIPT_TOOLS:
            return (
                f"{tool_name} is not available. No {tool_name} console script was "
                f"found in {self.tool_environment.bin_dir}. {name} is a dependency "
                f"of mcp-tools-py, so its installation is incomplete: reinstall "
                f"mcp-tools-py and restart the server."
            )

        info = get_environment_info(str(self.environment.interpreter))
        where = str(self.environment.interpreter)
        if not info.error:
            where = f"{where}, Python {info.version}"
        installed = info.distributions.get(name.lower())
        broken = (
            f" Distribution {name} {installed} is installed there, "
            f"so the installation is broken."
            if installed is not None
            else ""
        )
        return (
            f"{tool_name} is not available in the configured Python environment "
            f"({where}). Ensure --python-executable points to the environment "
            f"where {name} is installed.{broken} "
            f"Restart the server after installing."
        )

    def resolve_timeout(self, tool: ToolName, explicit: int | None = None) -> int:
        """Resolve the subprocess timeout in seconds for one program.

        Precedence: *explicit*, `<tool>-timeout`, `check-timeout`,
        `check_timeout` (`--check-timeout`), `toolkit_default_timeout`, then
        the built-in default.

        Args:
            tool: Name of the program the timeout applies to.
            explicit: Per-call timeout supplied by the caller, if any.

        Returns:
            Positive number of seconds.  A ``ValueError`` propagates when
            pyproject.toml is malformed or a configured value is invalid.
        """
        fallback = (
            self.check_timeout
            if self.check_timeout is not None
            else self.toolkit_default_timeout
        )
        return get_check_timeout(str(self.project_dir), tool, explicit, fallback)
