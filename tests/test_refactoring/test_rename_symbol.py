"""Tests for rope-based symbol renaming."""

from pathlib import Path
from unittest.mock import patch

import pytest

from mcp_tools_py.refactoring.rename_symbol import _rename_symbol_impl, rename_symbol
from mcp_tools_py.refactoring.rope_tools import RopeOutcome
from mcp_tools_py.utils.tool_wrapper import ToolFailure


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


def test_rename_symbol_refused_raises(project: Path) -> None:
    """An unknown symbol is an error."""
    with pytest.raises(ToolFailure, match="Symbol 'nope' not found"):
        rename_symbol(project, "src/foo.py", "nope", "x")


@pytest.mark.parametrize(
    "symbol_name,new_name",
    [
        ("my_func", "better_name"),
        ("MyClass", "BetterClass"),
        ("MY_VAR", "BETTER_VAR"),
    ],
    ids=["function", "class", "variable"],
)
def test_rename_symbol(sample_project: Path, symbol_name: str, new_name: str) -> None:
    """Rename various symbol types and verify references updated."""
    result = rename_symbol(sample_project, "src/foo.py", symbol_name, new_name)
    assert "modified" in result.lower()
    foo_text = (sample_project / "src" / "foo.py").read_text()
    assert new_name in foo_text
    assert symbol_name not in foo_text


def test_rename_updates_references(sample_project: Path) -> None:
    """Rename a function and verify all references are updated."""
    rename_symbol(sample_project, "src/foo.py", "my_func", "better_name")
    bar_text = (sample_project / "src" / "bar.py").read_text()
    assert "better_name" in bar_text
    assert "my_func" not in bar_text


def test_rename_dry_run(sample_project: Path) -> None:
    """Dry run reports changes without applying."""
    result = rename_symbol(
        sample_project, "src/foo.py", "my_func", "better_name", dry_run=True
    )
    assert "[DRY RUN]" in result
    foo_text = (sample_project / "src" / "foo.py").read_text()
    assert "def my_func" in foo_text


def test_rename_not_found(sample_project: Path) -> None:
    """Error with available symbols when symbol not found."""
    with pytest.raises(ToolFailure) as exc_info:
        rename_symbol(sample_project, "src/foo.py", "nonexistent", "new_name")
    assert "not found" in str(exc_info.value).lower()


def test_rope_does_not_create_ropeproject_folder(sample_project: Path) -> None:
    """After rename_symbol, assert no .ropeproject/ directory exists."""
    rename_symbol(sample_project, "src/foo.py", "my_func", "better_name")
    assert not (sample_project / ".ropeproject").exists()
