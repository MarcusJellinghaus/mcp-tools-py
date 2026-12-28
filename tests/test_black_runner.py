"""Tests for the black runner module."""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_tools_py.formatter import black_runner, common
from mcp_tools_py.formatter.black_runner import run_black
from mcp_tools_py.utils.python_environment import PythonEnvironment
from mcp_tools_py.utils.subprocess_runner import CommandResult
from tests.conftest import make_command_result
from tests.test_tool_availability._helpers import _dummy_python

_BLACK_BINARY = "/tool-env/bin/black"


@pytest.fixture(autouse=True)
def _fixed_formatter_binary(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pin the black binary, independent of the interpreter running the suite."""
    monkeypatch.setattr(
        black_runner, "formatter_binary", MagicMock(return_value=_BLACK_BINARY)
    )


@pytest.fixture(autouse=True)
def _fixed_version_line(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    """Pin the version banner so no test spawns a `--version` subprocess."""
    mock = MagicMock(return_value="black 0.0.0")
    monkeypatch.setattr(black_runner, "version_line", mock)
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


@patch("mcp_tools_py.formatter.black_runner.execute_command")
def test_run_black_success(mock_exec: MagicMock) -> None:
    mock_exec.return_value = _make_result(stdout="All done! ✨ 🍰 ✨")

    result = run_black("/usr/bin/python", ["src"], "/project")

    assert result.success is True
    assert "All done!" in result.output


@patch("mcp_tools_py.formatter.black_runner.execute_command")
def test_run_black_check_only_flag(mock_exec: MagicMock) -> None:
    mock_exec.return_value = _make_result()

    run_black("/usr/bin/python", ["src"], "/project", check_only=True)

    args = mock_exec.call_args
    command = args[1]["command"] if "command" in args[1] else args[0][0]
    assert "--check" in command


@patch("mcp_tools_py.formatter.black_runner.execute_command")
def test_run_black_normal_mode_no_check_flag(mock_exec: MagicMock) -> None:
    mock_exec.return_value = _make_result()

    run_black("/usr/bin/python", ["src"], "/project", check_only=False)

    args = mock_exec.call_args
    command = args[1]["command"] if "command" in args[1] else args[0][0]
    assert "--check" not in command


@patch("mcp_tools_py.formatter.black_runner.execute_command")
def test_run_black_failure(mock_exec: MagicMock) -> None:
    mock_exec.return_value = _make_result(
        return_code=1, stderr="error: cannot format file.py"
    )

    result = run_black("/usr/bin/python", ["src"], "/project")

    assert result.success is False
    assert "cannot format" in result.output


@patch("mcp_tools_py.formatter.black_runner.execute_command")
def test_run_black_keeps_long_output(mock_exec: MagicMock) -> None:
    """The runner no longer cuts at 200 lines; the global guard bounds output."""
    long_stdout = "\n".join(f"line {i}" for i in range(250))
    mock_exec.return_value = _make_result(stdout=long_stdout)

    result = run_black("/usr/bin/python", ["src"], "/project")

    lines = result.output.splitlines()
    assert len(lines) == 251  # version banner + 250 lines
    assert lines[-1] == "line 249"


@patch("mcp_tools_py.formatter.black_runner.execute_command")
def test_run_black_combines_stdout_stderr(mock_exec: MagicMock) -> None:
    mock_exec.return_value = _make_result(
        stdout="reformatted file.py", stderr="warning: something"
    )

    result = run_black("/usr/bin/python", ["src"], "/project")

    assert "reformatted file.py" in result.output
    assert "warning: something" in result.output


@patch("mcp_tools_py.formatter.black_runner.execute_command")
def test_run_black_parses_reformatted_files(mock_exec: MagicMock) -> None:
    mock_exec.return_value = _make_result(
        stderr="reformatted src/foo.py\nAll done! 1 file reformatted.",
    )

    result = run_black("/usr/bin/python", ["src"], "/project")

    assert result.files_changed == ["src/foo.py"]


@patch("mcp_tools_py.formatter.black_runner.execute_command")
def test_run_black_parses_would_reformat_files(mock_exec: MagicMock) -> None:
    mock_exec.return_value = _make_result(
        return_code=1,
        stderr="would reformat src/foo.py\nOh no! 1 file would be reformatted.",
    )

    result = run_black("/usr/bin/python", ["src"], "/project", check_only=True)

    assert result.files_changed == ["src/foo.py"]


@patch("mcp_tools_py.formatter.black_runner.execute_command")
def test_run_black_no_files_changed(mock_exec: MagicMock) -> None:
    mock_exec.return_value = _make_result(
        stderr="All done! ✨ 🍰 ✨\n1 file left unchanged.",
    )

    result = run_black("/usr/bin/python", ["src"], "/project")

    assert result.files_changed == []


@patch("mcp_tools_py.formatter.black_runner.execute_command")
def test_run_black_timeout_reports_reason(mock_exec: MagicMock) -> None:
    mock_exec.return_value = make_command_result(
        timed_out=True,
        execution_error="Process timed out after 5 seconds",
    )

    result = run_black("/usr/bin/python", ["src"], "/project", False, 5)

    assert result.success is False
    assert "timed out" in result.output
    assert "5" in result.output
    assert result.files_changed == []


@patch("mcp_tools_py.formatter.black_runner.execute_command")
def test_run_black_execution_error_reports_reason(mock_exec: MagicMock) -> None:
    mock_exec.return_value = make_command_result(
        execution_error="FileNotFoundError: black",
    )

    result = run_black("/usr/bin/python", ["src"], "/project")

    assert result.success is False
    assert "FileNotFoundError: black" in result.output
    assert result.files_changed == []


@patch("mcp_tools_py.formatter.black_runner.execute_command")
def test_run_black_forwards_timeout(mock_exec: MagicMock) -> None:
    mock_exec.return_value = _make_result()

    run_black("/usr/bin/python", ["src"], "/project", False, 45)

    assert mock_exec.call_args[1]["timeout_seconds"] == 45


@patch("mcp_tools_py.formatter.black_runner.execute_command")
def test_run_black_default_timeout(mock_exec: MagicMock) -> None:
    mock_exec.return_value = _make_result()

    run_black("/usr/bin/python", ["src"], "/project")

    assert mock_exec.call_args[1]["timeout_seconds"] == 120


@patch("mcp_tools_py.formatter.black_runner.execute_command")
def test_run_black_invokes_console_script(mock_exec: MagicMock) -> None:
    mock_exec.return_value = _make_result()

    run_black("/usr/bin/python", ["src"], "/project")

    command = mock_exec.call_args[0][0]
    assert command == [_BLACK_BINARY, "src"]
    assert "-m" not in command


@patch("mcp_tools_py.formatter.black_runner.execute_command")
def test_run_black_ignores_python_executable(mock_exec: MagicMock) -> None:
    mock_exec.return_value = _make_result()

    run_black("/usr/bin/python", ["src"], "/project")
    expected = mock_exec.call_args[0][0]
    run_black("/nonexistent/python", ["src"], "/project")

    assert mock_exec.call_args[0][0] == expected


@patch("mcp_tools_py.formatter.black_runner.execute_command")
def test_run_black_missing_binary(
    mock_exec: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(black_runner, "formatter_binary", MagicMock(return_value=None))

    result = run_black("/usr/bin/python", ["src"], "/project")

    mock_exec.assert_not_called()
    assert result.success is False
    assert "black is not available" in result.output
    assert result.files_changed == []


@patch("mcp_tools_py.formatter.black_runner.execute_command")
def test_run_black_uses_injected_environment(
    mock_exec: MagicMock, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(black_runner, "formatter_binary", common.formatter_binary)
    mock_exec.return_value = _make_result()
    environment = PythonEnvironment(Path(_dummy_python(tmp_path, "black")))

    run_black("/usr/bin/python", ["src"], "/project", environment=environment)

    expected = environment.binary("black")
    assert expected is not None
    assert mock_exec.call_args[0][0][0] == str(expected)


@patch("mcp_tools_py.formatter.black_runner.execute_command")
def test_run_black_output_starts_with_version_banner(
    mock_exec: MagicMock, _fixed_version_line: MagicMock
) -> None:
    mock_exec.return_value = _make_result(stderr="All done!")

    result = run_black("/usr/bin/python", ["src"], "/project", False, 45)

    assert result.output.splitlines()[0] == "black 0.0.0"
    tool, binary, timeout = _fixed_version_line.call_args[0]
    assert tool == "black"
    assert binary == mock_exec.call_args[0][0][0]
    assert timeout <= 45


@pytest.mark.parametrize(
    "command_result",
    [
        make_command_result(timed_out=True, execution_error="timed out"),
        make_command_result(execution_error="FileNotFoundError: black"),
    ],
    ids=["timed_out", "execution_error"],
)
@patch("mcp_tools_py.formatter.black_runner.execute_command")
def test_run_black_failure_paths_have_no_banner(
    mock_exec: MagicMock,
    _fixed_version_line: MagicMock,
    command_result: CommandResult,
) -> None:
    mock_exec.return_value = command_result

    result = run_black("/usr/bin/python", ["src"], "/project")

    _fixed_version_line.assert_not_called()
    assert "black 0.0.0" not in result.output


_CANNOT_PARSE = (
    "error: cannot format src/bad.py: Cannot parse for target version "
    "Python 3.12: 1:6: def f(:\nOh no! 1 file failed to reformat."
)


@pytest.mark.parametrize(
    "command_result",
    [
        make_command_result(timed_out=True, execution_error="timed out"),
        make_command_result(execution_error="FileNotFoundError: black"),
        make_command_result(return_code=123, stderr="error: cannot format x.py: boom"),
        make_command_result(
            return_code=123, stderr=f"{_CANNOT_PARSE}\nerror: cannot format y.py: boom"
        ),
        make_command_result(return_code=123, stderr="Oh no! internal error"),
        make_command_result(return_code=2, stderr="Error: No such option: --nope"),
    ],
    ids=[
        "timed_out",
        "execution_error",
        "exit_123_other_error",
        "exit_123_mixed_errors",
        "exit_123_no_error_line",
        "exit_2_usage",
    ],
)
@patch("mcp_tools_py.formatter.black_runner.execute_command")
def test_run_black_could_not_run_sets_failure(
    mock_exec: MagicMock, command_result: CommandResult
) -> None:
    mock_exec.return_value = command_result

    result = run_black("/usr/bin/python", ["src"], "/project")

    assert result.failure


def test_run_black_missing_binary_sets_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(black_runner, "formatter_binary", MagicMock(return_value=None))

    result = run_black("/usr/bin/python", ["src"], "/project")

    assert result.failure


@pytest.mark.parametrize(
    "command_result",
    [
        make_command_result(stderr="All done!"),
        make_command_result(
            return_code=1, stderr="would reformat src/foo.py\nOh no! 1 file would be"
        ),
        make_command_result(return_code=123, stderr=_CANNOT_PARSE),
    ],
    ids=["clean", "would_reformat", "exit_123_cannot_parse_only"],
)
@patch("mcp_tools_py.formatter.black_runner.execute_command")
def test_run_black_ran_has_no_failure(
    mock_exec: MagicMock, command_result: CommandResult
) -> None:
    mock_exec.return_value = command_result

    result = run_black("/usr/bin/python", ["src"], "/project", check_only=True)

    assert result.failure is None
    assert result.unparsable_files == []
