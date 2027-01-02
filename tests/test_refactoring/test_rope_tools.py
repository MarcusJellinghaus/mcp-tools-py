"""Tests for the shared helpers of the rope operations."""

from collections.abc import Callable
from pathlib import Path

import pytest

from mcp_tools_py.refactoring.move_module import move_module
from mcp_tools_py.refactoring.move_symbol import move_symbol
from mcp_tools_py.refactoring.rename_symbol import rename_symbol
from mcp_tools_py.refactoring.rope_tools import (
    _build_ignored_resources,
    _run_rope_subprocess,
)
from mcp_tools_py.utils.subprocess_runner import CommandResult
from mcp_tools_py.utils.tool_wrapper import ToolFailure
from tests.test_refactoring._rope_helpers import _child, _fake_execute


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


# --- gitignore filtering tests ---


def test_build_ignored_resources_defaults_without_gitignore(tmp_path: Path) -> None:
    """Without .gitignore, returns hardcoded defaults."""
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "__init__.py").write_text("")
    result = _build_ignored_resources(tmp_path)
    assert ".ropeproject" in result
    assert "__pycache__" in result
    assert ".git" in result
    assert "node_modules" in result


def test_build_ignored_resources_includes_gitignore_patterns(tmp_path: Path) -> None:
    """With .gitignore containing ignoreme/, the result includes ignoreme."""
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "__init__.py").write_text("")
    (tmp_path / "ignoreme").mkdir()
    (tmp_path / ".gitignore").write_text("ignoreme/\n")
    result = _build_ignored_resources(tmp_path)
    assert "ignoreme" in result
    # Defaults should still be present
    assert ".ropeproject" in result
    assert "__pycache__" in result


def test_build_ignored_resources_no_backslashes(tmp_path: Path) -> None:
    """Patterns must use forward slashes — Rope compiles them as regex."""
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "deep").mkdir()
    (tmp_path / ".gitignore").write_text("sub/deep/\n")
    result = _build_ignored_resources(tmp_path)
    for pattern in result:
        assert "\\" not in pattern, f"Backslash in pattern: {pattern!r}"
