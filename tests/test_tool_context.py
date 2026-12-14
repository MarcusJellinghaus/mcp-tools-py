"""Tests for ToolContext: availability, messages and timeout resolution."""

import dataclasses
import json
import logging
import textwrap
from pathlib import Path
from unittest.mock import patch

import pytest

from mcp_tools_py.utils.environment_info import PROBED_MODULES, EnvironmentInfo
from mcp_tools_py.utils.python_environment import PythonEnvironment
from mcp_tools_py.utils.tool_context import CONSOLE_SCRIPT_TOOLS, ToolContext
from tests.conftest import make_command_result, make_environment_info
from tests.test_tool_availability._helpers import _dummy_python

_GET_ENVIRONMENT_INFO = "mcp_tools_py.utils.tool_context.get_environment_info"
_EXECUTE_COMMAND = "mcp_tools_py.utils.environment_info.execute_command"
_LOGGER = "mcp_tools_py.utils.tool_context"


def _context(
    tmp_path: Path, *scripts: str, check_timeout: int | None = None
) -> ToolContext:
    """Build a context whose script directory holds exactly `scripts`.

    Returns:
        A ToolContext over a pinned dummy environment.
    """
    interpreter = _dummy_python(tmp_path, *scripts)
    environment = PythonEnvironment(Path(interpreter))
    return ToolContext(
        project_dir=tmp_path,
        environment=environment,
        tool_environment=environment,
        check_timeout=check_timeout,
    )


def _split_context(
    tmp_path: Path,
    *,
    project_scripts: tuple[str, ...] = (),
    tool_scripts: tuple[str, ...] = (),
) -> ToolContext:
    """Build a context whose two environments hold different scripts.

    Returns:
        A ToolContext over two pinned dummy environments.
    """
    tool_base = tmp_path / "toolenv"
    tool_base.mkdir(exist_ok=True)
    return ToolContext(
        project_dir=tmp_path,
        environment=PythonEnvironment(Path(_dummy_python(tmp_path, *project_scripts))),
        tool_environment=PythonEnvironment(
            Path(_dummy_python(tool_base, *tool_scripts))
        ),
    )


def _probe_stdout() -> str:
    """Build the JSON a successful probe writes, with every module importable.

    Returns:
        The probe's stdout as a JSON string.
    """
    return json.dumps(
        {
            "version": "3.11.9",
            "sys_path": [],
            "distributions": {},
            "importable": dict.fromkeys(PROBED_MODULES, True),
        }
    )


class TestIsToolAvailableConsoleScripts:
    """A console-script tool is a filesystem question, never a probe."""

    @pytest.mark.parametrize("tool_name", sorted(CONSOLE_SCRIPT_TOOLS))
    def test_present_then_absent(self, tmp_path: Path, tool_name: str) -> None:
        """The answer follows the console script on disk, and no probe runs."""
        context = _context(tmp_path, tool_name)

        with patch(_GET_ENVIRONMENT_INFO) as mock_info:
            assert context.is_tool_available(tool_name) is True

            binary = context.environment.binary(tool_name)
            assert binary is not None
            binary.unlink()

            assert context.is_tool_available(tool_name) is False
            mock_info.assert_not_called()


class TestConsoleScriptEnvironment:
    """A console-script tool is looked for in the tool env, not the project."""

    def test_script_in_tool_env_is_available(self, tmp_path: Path) -> None:
        """The tool env's copy is the one that counts."""
        context = _split_context(tmp_path, tool_scripts=("tach",))

        assert context.is_tool_available("tach") is True

    def test_script_only_in_project_env_is_unavailable(self, tmp_path: Path) -> None:
        """A copy next to --python-executable no longer answers for tach."""
        context = _split_context(tmp_path, project_scripts=("tach",))

        assert context.is_tool_available("tach") is False


class TestIsToolAvailableModules:
    """A `python -m` tool is answered by the one-shot environment probe."""

    def test_importable_module_is_available(self, tmp_path: Path) -> None:
        """A probe reporting the module importable means available."""
        context = _context(tmp_path)

        with patch(_GET_ENVIRONMENT_INFO, return_value=make_environment_info()):
            assert context.is_tool_available("pytest") is True

    def test_missing_module_is_unavailable(self, tmp_path: Path) -> None:
        """A probe reporting the module missing means unavailable."""
        context = _context(tmp_path)

        with patch(
            _GET_ENVIRONMENT_INFO, return_value=make_environment_info(pytest=False)
        ):
            assert context.is_tool_available("pytest") is False

    def test_missing_module_warning_names_installed_distribution(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """A missing module whose distribution is installed reads as broken."""
        context = _context(tmp_path)

        with (
            patch(
                _GET_ENVIRONMENT_INFO,
                return_value=make_environment_info(
                    distributions={"pytest": "8.0.0"}, pytest=False
                ),
            ),
            caplog.at_level(logging.WARNING, logger=_LOGGER),
        ):
            assert context.is_tool_available("pytest") is False

        assert any(
            "pytest 8.0.0" in record.getMessage() and "broken" in record.getMessage()
            for record in caplog.records
        )

    def test_failed_probe_fails_open_and_warns(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """A probe that could not be trusted reports the tool available."""
        context = _context(tmp_path)

        with (
            patch(
                _EXECUTE_COMMAND,
                return_value=make_command_result(
                    return_code=-1,
                    timed_out=True,
                    execution_error="Process timed out after 30 seconds",
                ),
            ),
            caplog.at_level(logging.WARNING, logger=_LOGGER),
        ):
            assert context.is_tool_available("pytest") is True

        assert any(
            "timed out" in record.getMessage() and "pytest" in record.getMessage()
            for record in caplog.records
        )

    def test_second_call_runs_no_further_subprocess(self, tmp_path: Path) -> None:
        """The probe cache lives in get_environment_info, not on any caller."""
        context = _context(tmp_path)

        with patch(
            _EXECUTE_COMMAND, return_value=make_command_result(stdout=_probe_stdout())
        ) as mock_exec:
            assert context.is_tool_available("pytest") is True
            assert context.is_tool_available("mypy") is True

        mock_exec.assert_called_once()


@pytest.mark.parametrize(
    ("info", "name", "expected"),
    [
        pytest.param(
            make_environment_info(), "pytest-json-report", True, id="installed"
        ),
        pytest.param(
            make_environment_info(distributions={}),
            "pytest-json-report",
            False,
            id="missing",
        ),
        pytest.param(
            EnvironmentInfo(
                version="", sys_path=(), distributions={}, importable={}, error="boom"
            ),
            "pytest-cov",
            True,
            id="probe-failed",
        ),
    ],
)
def test_is_distribution_available(
    tmp_path: Path, info: EnvironmentInfo, name: str, expected: bool
) -> None:
    """A distribution is looked up by exact name; a failed probe fails open."""
    context = _context(tmp_path)

    with patch(_GET_ENVIRONMENT_INFO, return_value=info):
        assert context.is_distribution_available(name) is expected


class TestUnavailableMessage:
    """Test the two unavailable-tool message templates."""

    def test_script_tool_message_reports_directory(self, tmp_path: Path) -> None:
        """A console-script tool names the tool env searched, never 'N/A'."""
        context = _split_context(tmp_path)

        message = context.unavailable_message("tach")

        assert "tach is not available" in message
        assert str(context.tool_environment.bin_dir) in message
        assert "reinstall mcp-tools-py" in message
        assert "restart the server" in message
        assert "--python-executable" not in message
        assert "N/A" not in message
        assert "--venv-path" not in message

    def test_probe_tool_message_reports_interpreter(self, tmp_path: Path) -> None:
        """A `python -m` tool names the resolved interpreter and its version."""
        context = _context(tmp_path)

        with patch(
            _GET_ENVIRONMENT_INFO,
            return_value=make_environment_info(version="3.12.1", pytest=False),
        ):
            message = context.unavailable_message("pytest")

        assert "pytest is not available" in message
        assert str(context.environment.interpreter) in message
        assert "Python 3.12.1" in message
        assert "--python-executable" in message
        assert "Restart the server" in message
        assert "--venv-path" not in message

    def test_probe_tool_message_reports_broken_install(self, tmp_path: Path) -> None:
        """An installed distribution that will not import is named as broken."""
        context = _context(tmp_path)

        with patch(
            _GET_ENVIRONMENT_INFO,
            return_value=make_environment_info(
                distributions={"mypy": "1.15.0"}, mypy=False
            ),
        ):
            message = context.unavailable_message("mypy")

        assert "mypy 1.15.0 is installed there" in message
        assert "broken" in message

    def test_lint_imports_message_names_import_linter(self, tmp_path: Path) -> None:
        """The package map names the distribution, not the tool."""
        context = _context(tmp_path)

        message = context.unavailable_message("lint-imports")

        assert "lint-imports is not available" in message
        assert "import-linter is a dependency" in message

    def test_lint_imports_reads_the_tool_env_like_the_others(
        self, tmp_path: Path
    ) -> None:
        """The issue's own scenario: only the tool env has the script.

        lint-imports is no longer carved out, so the tool env's copy answers
        for it, and the message names that directory when neither env has it.
        """
        context = _split_context(tmp_path, tool_scripts=("lint-imports",))

        assert context.is_tool_available("lint-imports") is True

        message = context.unavailable_message("lint-imports")

        assert str(context.tool_environment.bin_dir) in message
        assert str(context.environment.bin_dir) not in message
        assert "reinstall mcp-tools-py" in message
        assert "--python-executable" not in message

    def test_unmapped_tool_installs_under_its_own_name(self, tmp_path: Path) -> None:
        """A tool absent from the package map is named by its key."""
        context = _context(tmp_path)

        message = context.unavailable_message("ruff")

        assert "ruff is a dependency" in message


class TestResolveTimeout:
    """Tests for ToolContext.resolve_timeout."""

    def test_cli_timeout_applies_to_every_tool(self, tmp_path: Path) -> None:
        """check_timeout from the CLI overrides both built-in defaults."""
        context = _context(tmp_path, check_timeout=45)

        assert context.resolve_timeout("mypy") == 45
        assert context.resolve_timeout("pytest") == 45

    def test_built_in_defaults_without_configuration(self, tmp_path: Path) -> None:
        """Without configuration, pytest gets 300 and everything else 120."""
        context = _context(tmp_path)

        assert context.resolve_timeout("mypy") == 120
        assert context.resolve_timeout("pytest") == 300

    def test_pyproject_value_beats_cli_timeout(self, tmp_path: Path) -> None:
        """A per-tool pyproject value wins over --check-timeout."""
        (tmp_path / "pyproject.toml").write_text(
            textwrap.dedent("""\
                [tool.mcp-tools-py]
                mypy-timeout = 600
                """)
        )
        context = _context(tmp_path, check_timeout=45)

        assert context.resolve_timeout("mypy") == 600
        assert context.resolve_timeout("pylint") == 45

    def test_explicit_argument_wins(self, tmp_path: Path) -> None:
        """An explicit per-call value beats the server-level timeout."""
        context = _context(tmp_path, check_timeout=45)

        assert context.resolve_timeout("mypy", 90) == 90

    def test_toolkit_default_replaces_built_in_default(self, tmp_path: Path) -> None:
        """Without configuration, the toolkit default is used."""
        context = dataclasses.replace(_context(tmp_path), toolkit_default_timeout=600)

        assert context.resolve_timeout("mypy") == 600

    def test_cli_timeout_beats_toolkit_default(self, tmp_path: Path) -> None:
        """--check-timeout outranks the toolkit default."""
        context = dataclasses.replace(
            _context(tmp_path, check_timeout=50), toolkit_default_timeout=600
        )

        assert context.resolve_timeout("mypy") == 50

    def test_pyproject_value_beats_toolkit_default(self, tmp_path: Path) -> None:
        """A per-tool pyproject value outranks the toolkit default."""
        (tmp_path / "pyproject.toml").write_text(
            textwrap.dedent("""\
                [tool.mcp-tools-py]
                mypy-timeout = 30
                """)
        )
        context = dataclasses.replace(_context(tmp_path), toolkit_default_timeout=600)

        assert context.resolve_timeout("mypy") == 30


def test_context_is_frozen(tmp_path: Path) -> None:
    """A registrar cannot rewrite what the server configured."""
    context = _context(tmp_path)

    with pytest.raises(dataclasses.FrozenInstanceError):
        context.test_folder = "other"  # type: ignore[misc]
