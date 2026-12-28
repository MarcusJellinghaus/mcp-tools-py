"""Typed outcomes of the rope operations and the errors the public functions raise."""

import subprocess
from collections.abc import Callable
from pathlib import Path
from unittest.mock import patch

import pytest

from mcp_tools_py.refactoring.rope_tools import (
    RopeOutcome,
    _move_module_impl,
    _move_symbol_impl,
    _rename_symbol_impl,
    _run_rope_subprocess,
    move_module,
    move_symbol,
    rename_symbol,
)
from mcp_tools_py.utils.subprocess_runner import CommandResult
from mcp_tools_py.utils.tool_wrapper import ToolFailure

_ROLLBACK = "Rope changes cannot be rolled back"


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A package with one module defining three symbols and one consumer."""
    src = tmp_path / "src"
    src.mkdir()
    (src / "__init__.py").write_text("")
    (src / "foo.py").write_text(
        "def my_func():\n    return 42\n\n\nclass MyClass:\n    pass\n"
    )
    (src / "bar.py").write_text("from src.foo import my_func\n\nX = my_func()\n")
    return tmp_path


def _fake_execute(result: CommandResult) -> Callable[..., CommandResult]:
    """A stand-in for execute_command that returns `result`."""

    def _fake(*_args: object, **_kwargs: object) -> CommandResult:
        return result

    return _fake


def _child(stdout: str, return_code: int = 0) -> CommandResult:
    """A finished child process with `stdout`."""
    return CommandResult(
        return_code=return_code, stdout=stdout, stderr="", timed_out=False
    )


# --- _impl statuses ---


@pytest.mark.parametrize(
    ("names", "dest", "expected"),
    [
        (["my_func", "my_func"], "src/baz.py", "Duplicate symbol names"),
        (["nope"], "src/baz.py", "Symbol 'nope' not found"),
        (["my_func"], "src/bar.py", None),
    ],
    ids=["duplicate", "not-found", "collision"],
)
def test_move_symbol_impl_refuses_invalid_requests(
    project: Path, names: list[str], dest: str, expected: str | None
) -> None:
    """Validation stops the move before any file changes."""
    if expected is None:
        (project / "src" / "bar.py").write_text("def my_func(): pass\n")
        expected = "Name collision"
    outcome = _move_symbol_impl(project, "src/foo.py", names, dest, dry_run=False)
    assert outcome.status == "refused"
    assert expected in outcome.text
    assert not (project / "src" / "baz.py").exists()


@pytest.mark.parametrize("dry_run", [False, True], ids=["real", "dry-run"])
def test_move_symbol_impl_done(project: Path, dry_run: bool) -> None:
    """A move and its preview are both done."""
    outcome = _move_symbol_impl(
        project, "src/foo.py", ["my_func"], "src/baz.py", dry_run=dry_run
    )
    assert outcome.status == "done"


def test_move_symbol_impl_rope_error_is_failed(project: Path) -> None:
    """An exception from rope is a failure."""
    with patch("rope.refactor.move.create_move", side_effect=RuntimeError("boom")):
        outcome = _move_symbol_impl(
            project, "src/foo.py", ["my_func"], "src/baz.py", dry_run=False
        )
    assert outcome == RopeOutcome("failed", "Error moving symbol: boom")


def test_rename_symbol_impl_statuses(project: Path) -> None:
    """Unknown symbol is refused, a rope error failed, a rename done."""
    refused = _rename_symbol_impl(project, "src/foo.py", "nope", "x", dry_run=False)
    assert refused.status == "refused"
    with patch("rope.refactor.rename.Rename", side_effect=RuntimeError("boom")):
        failed = _rename_symbol_impl(
            project, "src/foo.py", "my_func", "x", dry_run=False
        )
    assert failed == RopeOutcome("failed", "Error renaming 'my_func': boom")
    preview = _rename_symbol_impl(project, "src/foo.py", "my_func", "x", dry_run=True)
    assert preview.status == "done"
    done = _rename_symbol_impl(project, "src/foo.py", "my_func", "x", dry_run=False)
    assert done.status == "done"


def test_move_module_impl_statuses(project: Path) -> None:
    """A rope error is failed; a preview and a move are done."""
    with patch("rope.refactor.move.create_move", side_effect=RuntimeError("boom")):
        failed = _move_module_impl(project, "src/foo.py", "src/sub", dry_run=False)
    assert failed.status == "failed"
    assert "Error moving module 'src/foo.py': boom" in failed.text
    preview = _move_module_impl(project, "src/foo.py", "src/other", dry_run=True)
    assert preview.status == "done"
    assert not (project / "src" / "other").exists()
    done = _move_module_impl(project, "src/foo.py", "src/sub", dry_run=False)
    assert done.status == "done"
    assert (project / "src" / "sub" / "foo.py").exists()


def test_move_module_impl_untracked_file_is_refused(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An untracked file inside a git repo is refused before rope runs."""
    monkeypatch.setattr(
        "mcp_tools_py.refactoring.rope_tools._is_git_repo", lambda _p: True
    )
    monkeypatch.setattr(
        "mcp_tools_py.refactoring.rope_tools._is_git_tracked", lambda _p, _f: False
    )
    outcome = _move_module_impl(project, "src/foo.py", "src/sub", dry_run=False)
    assert outcome.status == "refused"
    assert "not tracked by git" in outcome.text


def test_move_module_impl_file_left_in_place_is_failed(project: Path) -> None:
    """Rope rewriting imports without moving the file is a failure."""
    with patch("rope.base.project.Project.do"):
        outcome = _move_module_impl(project, "src/foo.py", "src/sub", dry_run=False)
    assert outcome.status == "failed"
    assert "WARNING: Imports were rewritten" in outcome.text
    assert "completed successfully" not in outcome.text


# --- _run_rope_subprocess ---


@pytest.mark.parametrize(
    ("result", "expected"),
    [
        (
            CommandResult(return_code=-1, stdout="", stderr="", timed_out=True),
            "Error: move_symbol timed out after 120s",
        ),
        (
            CommandResult(
                return_code=1,
                stdout="",
                stderr="",
                timed_out=False,
                execution_error="spawn failed",
            ),
            "Error running move_symbol: spawn failed",
        ),
        (_child('{"error": "KeyError: x"}', 1), "Error in move_symbol: KeyError: x"),
        (_child("Traceback", 1), "Error running move_symbol (exit 1): "),
        (_child('{"error": "boom"}'), "Error in move_symbol: boom"),
        (_child("not json"), "not json"),
        (_child('{"status": "odd", "result": "x"}'), '{"status": "odd"'),
    ],
    ids=[
        "timeout",
        "exec-error",
        "exit-1-json",
        "exit-1",
        "error",
        "bad-json",
        "bad-status",
    ],
)
def test_run_rope_subprocess_failures(
    monkeypatch: pytest.MonkeyPatch, result: CommandResult, expected: str
) -> None:
    """Every way the child can fail to deliver is a failed outcome."""
    monkeypatch.setattr(
        "mcp_tools_py.refactoring.rope_tools.execute_command", _fake_execute(result)
    )
    outcome = _run_rope_subprocess("move_symbol", {"project_dir": "."})
    assert outcome.status == "failed"
    assert outcome.text.startswith(expected)


@pytest.mark.parametrize("status", ["done", "refused", "failed"])
def test_run_rope_subprocess_passes_child_status(
    monkeypatch: pytest.MonkeyPatch, status: str
) -> None:
    """The child's status and text are returned as they are."""
    stdout = f'{{"status": "{status}", "result": "text"}}'
    monkeypatch.setattr(
        "mcp_tools_py.refactoring.rope_tools.execute_command",
        _fake_execute(_child(stdout)),
    )
    assert _run_rope_subprocess("move_symbol", {"project_dir": "."}) == (
        status,
        "text",
    )


# --- public functions ---


def test_move_symbol_refused_raises_without_rollback_text(project: Path) -> None:
    """A refused move names no rollback and leaves no new files."""
    with pytest.raises(ToolFailure) as exc_info:
        move_symbol(project, "src/foo.py", ["nope"], "src/sub/new.py")
    assert "Symbol 'nope' not found" in str(exc_info.value)
    assert _ROLLBACK not in str(exc_info.value)
    assert not (project / "src" / "sub").exists()


def test_move_symbol_failed_raises_with_rollback_text(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failed move says what moved and that it cannot be rolled back."""
    monkeypatch.setattr(
        "mcp_tools_py.refactoring.rope_tools.execute_command",
        _fake_execute(_child('{"status": "failed", "result": "Error moving: x"}')),
    )
    with pytest.raises(ToolFailure) as exc_info:
        move_symbol(project, "src/foo.py", ["my_func"], "src/baz.py")
    message = str(exc_info.value)
    assert message.startswith("Error moving: x")
    assert _ROLLBACK in message
    assert "Not moved: my_func" in message


def test_move_symbol_failed_dry_run_raises(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A dry run that fails is an error too."""
    monkeypatch.setattr(
        "mcp_tools_py.refactoring.rope_tools.execute_command",
        _fake_execute(
            CommandResult(return_code=-1, stdout="", stderr="", timed_out=True)
        ),
    )
    with pytest.raises(ToolFailure, match="timed out"):
        move_symbol(project, "src/foo.py", ["my_func"], "src/baz.py", dry_run=True)


@pytest.mark.parametrize(
    "call",
    [
        lambda p: move_symbol(p, "src/missing.py", ["x"], "src/baz.py"),
        lambda p: rename_symbol(p, "src/missing.py", "x", "y"),
        lambda p: move_module(p, "src/missing.py", "src/sub"),
    ],
    ids=["move_symbol", "rename_symbol", "move_module"],
)
def test_missing_source_file_raises(project: Path, call: Callable[[Path], str]) -> None:
    """A source file that does not exist is an error."""
    with pytest.raises(ToolFailure, match="Error: file not found: src/missing.py"):
        call(project)


def test_rename_symbol_refused_raises(project: Path) -> None:
    """An unknown symbol is an error."""
    with pytest.raises(ToolFailure, match="Symbol 'nope' not found"):
        rename_symbol(project, "src/foo.py", "nope", "x")


def test_move_module_left_in_place_raises(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A move_module whose file stays in place is an error."""
    stdout = '{"status": "failed", "result": "WARNING: Imports were rewritten"}'
    monkeypatch.setattr(
        "mcp_tools_py.refactoring.rope_tools.execute_command",
        _fake_execute(_child(stdout)),
    )
    with pytest.raises(ToolFailure, match="WARNING: Imports were rewritten"):
        move_module(project, "src/foo.py", "src/sub")


def test_rope_cli_prints_status(project: Path) -> None:
    """The child prints the status next to the result text."""
    import json
    import sys

    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "mcp_tools_py.refactoring.rope_cli",
            "rename_symbol",
            json.dumps(
                {
                    "project_dir": str(project),
                    "file_path": "src/foo.py",
                    "symbol_name": "nope",
                    "new_name": "x",
                    "dry_run": True,
                }
            ),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    output = json.loads(proc.stdout)
    assert output["status"] == "refused"
    assert "Symbol 'nope' not found" in output["result"]
