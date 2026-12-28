"""Tests for the isort runner module."""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_tools_py.formatter import common, isort_runner
from mcp_tools_py.formatter.isort_runner import run_isort
from mcp_tools_py.utils.python_environment import PythonEnvironment
from mcp_tools_py.utils.subprocess_runner import CommandResult
from tests.conftest import make_command_result
from tests.test_tool_availability._helpers import _dummy_python

_ISORT_BINARY = "/tool-env/bin/isort"

# Verbatim isort warning text (prefix included), with the trigger character
# described rather than pasted: embedding a real one would make this file
# unreadable to isort on Windows and invisible to the check it tests.
_UNPARSABLE_OUTPUT = (
    "<frozen runpy>:88: UserWarning: Unable to parse file "
    "src\\mcp_tools_py\\code_checker_pytest\\reporting.py due to "
    "'charmap' codec can't encode character in position 23: "
    "character maps to <undefined>\n"
    "Skipped 2 files\n"
    "<frozen runpy>:88: UserWarning: Unable to parse file "
    "tests\\my dir\\test_black_runner.py due to "
    "'charmap' codec can't encode character in position 4: "
    "character maps to <undefined>\n"
)


@pytest.fixture(autouse=True)
def _fixed_formatter_binary(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pin the isort binary, independent of the interpreter running the suite."""
    monkeypatch.setattr(
        isort_runner, "formatter_binary", MagicMock(return_value=_ISORT_BINARY)
    )


@pytest.fixture(autouse=True)
def _fixed_version_line(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    """Pin the version banner so no test spawns a `--version` subprocess."""
    mock = MagicMock(return_value="isort 0.0.0")
    monkeypatch.setattr(isort_runner, "version_line", mock)
    return mock


def _make_result(
    return_code: int = 0,
    stdout: str = "",
    stderr: str = "",
) -> CommandResult:
    """Create a CommandResult for testing."""
    return CommandResult(
        return_code=return_code,
        stdout=stdout,
        stderr=stderr,
        timed_out=False,
    )


@patch("mcp_tools_py.formatter.isort_runner.execute_command")
def test_run_isort_success(mock_exec: MagicMock) -> None:
    mock_exec.return_value = _make_result(stdout="Fixing imports")

    result = run_isort("/usr/bin/python", ["src"], "/project")

    assert result.success is True
    assert "Fixing imports" in result.output


@patch("mcp_tools_py.formatter.isort_runner.execute_command")
def test_run_isort_check_only_flag(mock_exec: MagicMock) -> None:
    mock_exec.return_value = _make_result()

    run_isort("/usr/bin/python", ["src"], "/project", check_only=True)

    args = mock_exec.call_args
    command = args[1]["command"] if "command" in args[1] else args[0][0]
    assert "--check-only" in command


@patch("mcp_tools_py.formatter.isort_runner.execute_command")
def test_run_isort_normal_mode_no_check_flag(mock_exec: MagicMock) -> None:
    mock_exec.return_value = _make_result()

    run_isort("/usr/bin/python", ["src"], "/project", check_only=False)

    args = mock_exec.call_args
    command = args[1]["command"] if "command" in args[1] else args[0][0]
    assert "--check-only" not in command


@patch("mcp_tools_py.formatter.isort_runner.execute_command")
def test_run_isort_failure(mock_exec: MagicMock) -> None:
    mock_exec.return_value = _make_result(
        return_code=1, stderr="ERROR: imports are incorrectly sorted"
    )

    result = run_isort("/usr/bin/python", ["src"], "/project")

    assert result.success is False
    assert "incorrectly sorted" in result.output


@patch("mcp_tools_py.formatter.isort_runner.execute_command")
def test_run_isort_keeps_long_output(mock_exec: MagicMock) -> None:
    """The runner no longer cuts at 200 lines; the global guard bounds output."""
    long_stdout = "\n".join(f"line {i}" for i in range(250))
    mock_exec.return_value = _make_result(stdout=long_stdout)

    result = run_isort("/usr/bin/python", ["src"], "/project")

    lines = result.output.splitlines()
    assert len(lines) == 251  # version banner + 250 lines
    assert lines[-1] == "line 249"


@patch("mcp_tools_py.formatter.isort_runner.execute_command")
def test_run_isort_combines_stdout_stderr(mock_exec: MagicMock) -> None:
    mock_exec.return_value = _make_result(
        stdout="Fixing file.py", stderr="warning: something"
    )

    result = run_isort("/usr/bin/python", ["src"], "/project")

    assert "Fixing file.py" in result.output
    assert "warning: something" in result.output


@patch("mcp_tools_py.formatter.isort_runner.execute_command")
def test_run_isort_parses_fixing_files(mock_exec: MagicMock) -> None:
    mock_exec.return_value = _make_result(
        stdout="Fixing src/foo.py",
    )

    result = run_isort("/usr/bin/python", ["src"], "/project")

    assert result.files_changed == ["src/foo.py"]


@patch("mcp_tools_py.formatter.isort_runner.execute_command")
def test_run_isort_parses_check_mode_errors(mock_exec: MagicMock) -> None:
    mock_exec.return_value = _make_result(
        return_code=1,
        stderr="ERROR: src/foo.py Imports are incorrectly sorted and/or formatted.",
    )

    result = run_isort("/usr/bin/python", ["src"], "/project", check_only=True)

    assert result.files_changed == ["src/foo.py"]


@patch("mcp_tools_py.formatter.isort_runner.execute_command")
def test_run_isort_no_files_changed(mock_exec: MagicMock) -> None:
    mock_exec.return_value = _make_result(
        stdout="Skipping file as it has already been sorted.",
    )

    result = run_isort("/usr/bin/python", ["src"], "/project")

    assert result.files_changed == []


@patch("mcp_tools_py.formatter.isort_runner.execute_command")
def test_run_isort_unparsable_files_fail_despite_exit_zero(
    mock_exec: MagicMock,
) -> None:
    mock_exec.return_value = _make_result(return_code=0, stderr=_UNPARSABLE_OUTPUT)

    result = run_isort("/usr/bin/python", ["src"], "/project", check_only=True)

    assert result.unparsable_files == [
        "src\\mcp_tools_py\\code_checker_pytest\\reporting.py",
        "tests\\my dir\\test_black_runner.py",
    ]
    assert result.success is False


@patch("mcp_tools_py.formatter.isort_runner.execute_command")
def test_run_isort_timeout_reports_reason(mock_exec: MagicMock) -> None:
    mock_exec.return_value = make_command_result(
        timed_out=True,
        execution_error="Process timed out after 5 seconds",
    )

    result = run_isort("/usr/bin/python", ["src"], "/project", False, 5)

    assert result.success is False
    assert "timed out" in result.output
    assert "5" in result.output
    assert result.files_changed == []


@patch("mcp_tools_py.formatter.isort_runner.execute_command")
def test_run_isort_execution_error_reports_reason(mock_exec: MagicMock) -> None:
    mock_exec.return_value = make_command_result(
        execution_error="FileNotFoundError: isort",
    )

    result = run_isort("/usr/bin/python", ["src"], "/project")

    assert result.success is False
    assert "FileNotFoundError: isort" in result.output
    assert result.files_changed == []


@patch("mcp_tools_py.formatter.isort_runner.execute_command")
def test_run_isort_forwards_timeout(mock_exec: MagicMock) -> None:
    mock_exec.return_value = _make_result()

    run_isort("/usr/bin/python", ["src"], "/project", False, 45)

    assert mock_exec.call_args[1]["timeout_seconds"] == 45


@patch("mcp_tools_py.formatter.isort_runner.execute_command")
def test_run_isort_default_timeout(mock_exec: MagicMock) -> None:
    mock_exec.return_value = _make_result()

    run_isort("/usr/bin/python", ["src"], "/project")

    assert mock_exec.call_args[1]["timeout_seconds"] == 120


@patch("mcp_tools_py.formatter.isort_runner.execute_command")
def test_run_isort_invokes_console_script(mock_exec: MagicMock) -> None:
    mock_exec.return_value = _make_result()

    run_isort("/usr/bin/python", ["src"], "/project")

    command = mock_exec.call_args[0][0]
    assert command == [_ISORT_BINARY, "src"]
    assert "-m" not in command


@patch("mcp_tools_py.formatter.isort_runner.execute_command")
def test_run_isort_ignores_python_executable(mock_exec: MagicMock) -> None:
    mock_exec.return_value = _make_result()

    run_isort("/usr/bin/python", ["src"], "/project")
    expected = mock_exec.call_args[0][0]
    run_isort("/nonexistent/python", ["src"], "/project")

    assert mock_exec.call_args[0][0] == expected


@patch("mcp_tools_py.formatter.isort_runner.execute_command")
def test_run_isort_missing_binary(
    mock_exec: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(isort_runner, "formatter_binary", MagicMock(return_value=None))

    result = run_isort("/usr/bin/python", ["src"], "/project")

    mock_exec.assert_not_called()
    assert result.success is False
    assert "isort is not available" in result.output
    assert result.files_changed == []


@patch("mcp_tools_py.formatter.isort_runner.execute_command")
def test_run_isort_uses_injected_environment(
    mock_exec: MagicMock, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(isort_runner, "formatter_binary", common.formatter_binary)
    mock_exec.return_value = _make_result()
    environment = PythonEnvironment(Path(_dummy_python(tmp_path, "isort")))

    run_isort("/usr/bin/python", ["src"], "/project", environment=environment)

    expected = environment.binary("isort")
    assert expected is not None
    assert mock_exec.call_args[0][0][0] == str(expected)


@patch("mcp_tools_py.formatter.isort_runner.execute_command")
def test_run_isort_output_starts_with_version_banner(
    mock_exec: MagicMock, _fixed_version_line: MagicMock
) -> None:
    mock_exec.return_value = _make_result(stdout="Fixing src/foo.py")

    result = run_isort("/usr/bin/python", ["src"], "/project", False, 45)

    assert result.output.splitlines()[0] == "isort 0.0.0"
    assert result.files_changed == ["src/foo.py"]
    tool, binary, timeout = _fixed_version_line.call_args[0]
    assert tool == "isort"
    assert binary == mock_exec.call_args[0][0][0]
    assert timeout <= 45


@pytest.mark.parametrize(
    "command_result",
    [
        make_command_result(timed_out=True, execution_error="timed out"),
        make_command_result(execution_error="FileNotFoundError: isort"),
    ],
    ids=["timed_out", "execution_error"],
)
@patch("mcp_tools_py.formatter.isort_runner.execute_command")
def test_run_isort_failure_paths_have_no_banner(
    mock_exec: MagicMock,
    _fixed_version_line: MagicMock,
    command_result: CommandResult,
) -> None:
    mock_exec.return_value = command_result

    result = run_isort("/usr/bin/python", ["src"], "/project")

    _fixed_version_line.assert_not_called()
    assert "isort 0.0.0" not in result.output


@pytest.mark.parametrize(
    "command_result",
    [
        make_command_result(timed_out=True, execution_error="timed out"),
        make_command_result(execution_error="FileNotFoundError: isort"),
    ],
    ids=["timed_out", "execution_error"],
)
@patch("mcp_tools_py.formatter.isort_runner.execute_command")
def test_run_isort_could_not_run_sets_failure(
    mock_exec: MagicMock, command_result: CommandResult
) -> None:
    mock_exec.return_value = command_result

    result = run_isort("/usr/bin/python", ["src"], "/project")

    assert result.failure


def test_run_isort_missing_binary_sets_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(isort_runner, "formatter_binary", MagicMock(return_value=None))

    result = run_isort("/usr/bin/python", ["src"], "/project")

    assert result.failure


@pytest.mark.parametrize(
    "command_result",
    [
        make_command_result(stdout="Fixing src/foo.py"),
        make_command_result(
            return_code=1,
            stderr="ERROR: src/foo.py Imports are incorrectly sorted and/or formatted.",
        ),
        make_command_result(stderr=_UNPARSABLE_OUTPUT),
    ],
    ids=["fixed", "would_sort", "unparsable"],
)
@patch("mcp_tools_py.formatter.isort_runner.execute_command")
def test_run_isort_ran_has_no_failure(
    mock_exec: MagicMock, command_result: CommandResult
) -> None:
    mock_exec.return_value = command_result

    result = run_isort("/usr/bin/python", ["src"], "/project")

    assert result.failure is None
