"""Tests for the move_module refactoring operation."""

from pathlib import Path
from unittest.mock import patch

import pytest

from mcp_tools_py.refactoring.move_module import (
    _is_git_repo,
    _is_git_tracked,
    _move_module_impl,
    move_module,
)
from mcp_tools_py.utils.subprocess_runner import CommandResult
from mcp_tools_py.utils.tool_wrapper import ToolFailure
from tests.test_refactoring._rope_helpers import _child, _fake_execute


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
        "mcp_tools_py.refactoring.move_module._is_git_repo", lambda _p: True
    )
    monkeypatch.setattr(
        "mcp_tools_py.refactoring.move_module._is_git_tracked", lambda _p, _f: False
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


def test_move_module(sample_project: Path) -> None:
    """Move a module to a new package, verify imports updated."""
    (sample_project / "src" / "subpkg").mkdir()
    (sample_project / "src" / "subpkg" / "__init__.py").write_text("")
    result = move_module(sample_project, "src/foo.py", "src/subpkg")
    assert "modified" in result.lower()
    assert (sample_project / "src" / "subpkg" / "foo.py").exists()
    bar_text = (sample_project / "src" / "bar.py").read_text()
    assert "subpkg" in bar_text


def test_move_module_dry_run(sample_project: Path) -> None:
    """Dry run reports changes without applying."""
    (sample_project / "src" / "subpkg").mkdir()
    (sample_project / "src" / "subpkg" / "__init__.py").write_text("")
    result = move_module(sample_project, "src/foo.py", "src/subpkg", dry_run=True)
    assert "[DRY RUN]" in result
    # foo.py should still be in original location
    assert (sample_project / "src" / "foo.py").exists()


def test_move_module_attribute_error_hint(sample_project: Path) -> None:
    """When rope raises AttributeError, original text + actionable hint appear."""
    from unittest.mock import patch

    from mcp_tools_py.refactoring.move_module import _move_module_impl

    with patch(
        "rope.refactor.move.create_move",
        side_effect=AttributeError("'NoneType' object has no attribute 'is_folder'"),
    ):
        outcome = _move_module_impl(
            sample_project, "src/foo.py", "src/pkg", dry_run=True
        )
    assert outcome.status == "failed"
    result = outcome.text
    # Original error text preserved for debugging
    assert "is_folder" in result
    # Actionable hint appended
    assert "Hint:" in result
    assert "move the file manually" in result
    # The temp dest package created for the dry run was cleaned up
    assert not (sample_project / "src" / "pkg").exists()


@pytest.mark.parametrize(
    "result",
    [
        # Same return code as "not tracked": only timed_out tells them apart.
        CommandResult(return_code=1, stdout="", stderr="", timed_out=True),
        CommandResult(
            return_code=1,
            stdout="",
            stderr="",
            timed_out=False,
            execution_error="FileNotFoundError: git",
        ),
    ],
    ids=["timeout", "git-missing"],
)
def test_git_helpers_when_git_check_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, result: CommandResult
) -> None:
    """A failed git check means "no repo" but "assume tracked"."""
    monkeypatch.setattr(
        "mcp_tools_py.refactoring.move_module.execute_command",
        lambda *_a, **_k: result,
    )
    assert _is_git_repo(tmp_path) is False
    assert _is_git_tracked(tmp_path, "x.py") is True
