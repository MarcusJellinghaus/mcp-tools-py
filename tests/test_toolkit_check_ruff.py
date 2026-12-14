"""Tests for how PythonToolkit's `check` action runs ruff."""

from pathlib import Path

import pytest
from mcp_coder_utils.toolkit import ActionRequest, ActionResult

from mcp_tools_py.code_checker_mypy.models import MypyResult
from mcp_tools_py.toolkit import PythonToolkit
from mcp_tools_py.utils.subprocess_runner import CommandResult
from tests.conftest import make_command_result
from tests.test_toolkit_check import _CLEAN_SRC, _write_check_project


def _run_quick(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, command_result: CommandResult
) -> tuple[ActionResult, list[list[str]]]:
    """Run check@quick with mypy clean and ruff's subprocess faked.

    Returns:
        The ActionResult and the commands passed to execute_command.
    """
    _write_check_project(tmp_path, _CLEAN_SRC)
    commands: list[list[str]] = []

    def fake_mypy(*args: object, **kwargs: object) -> MypyResult:
        del args, kwargs
        return MypyResult(return_code=0, messages=[])

    def fake_execute_command(
        command: list[str], *args: object, **kwargs: object
    ) -> CommandResult:
        del args, kwargs
        commands.append(command)
        return command_result

    monkeypatch.setattr("mcp_tools_py.toolkit_checks.run_mypy_check", fake_mypy)
    monkeypatch.setattr(
        "mcp_tools_py.toolkit_checks.execute_command", fake_execute_command
    )
    request = ActionRequest(
        action="check", depth="quick", project_dir=tmp_path, params={}
    )
    return PythonToolkit().run(request), commands


def test_command_never_fixes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    result, commands = _run_quick(
        tmp_path, monkeypatch, make_command_result(0, stdout="[]")
    )

    assert result.status == "ok"
    assert len(commands) == 1
    command = commands[0]
    assert command[-1] == "src"
    assert "--no-fix" in command[:-1]
    assert "--no-fix-only" in command[:-1]


@pytest.mark.parametrize(
    ("stderr", "summary", "raw"),
    [
        (
            "ruff failed\n  Cause: Failed to parse ruff.toml\n",
            "mypy found no issues.; ruff failed Cause: Failed to parse ruff.toml",
            "ruff failed\n  Cause: Failed to parse ruff.toml",
        ),
        ("", "mypy found no issues.; ruff exited with code 2", ""),
    ],
)
def test_exit_code_2_is_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    stderr: str,
    summary: str,
    raw: str,
) -> None:
    result, _ = _run_quick(
        tmp_path,
        monkeypatch,
        make_command_result(return_code=2, stdout="", stderr=stderr),
    )

    assert result.status == "error"
    assert result.summary == summary
    assert "\n" not in result.summary
    assert result.raw == raw
    assert result.findings == []
