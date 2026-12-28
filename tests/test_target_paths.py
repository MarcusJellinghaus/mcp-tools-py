"""Tests for check_named_paths."""

from pathlib import Path

import pytest

from mcp_tools_py.utils.target_paths import check_named_paths
from mcp_tools_py.utils.tool_wrapper import ToolFailure


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A project with a `src` folder and a `setup.py` file."""
    root = tmp_path / "project"
    (root / "src").mkdir(parents=True)
    (root / "setup.py").write_text("", encoding="utf-8")
    return root


def test_none_passes(project: Path) -> None:
    """No paths named: nothing to check."""
    check_named_paths(str(project), None, "target_directories")


def test_empty_list_is_refused(project: Path) -> None:
    """An empty list is refused with a hint to omit the argument."""
    with pytest.raises(ToolFailure, match="target_directories must not be empty"):
        check_named_paths(str(project), [], "target_directories")


@pytest.mark.parametrize("entry", ["", "  "])
def test_blank_entry_is_refused(project: Path, entry: str) -> None:
    """An empty or blank entry is refused."""
    with pytest.raises(ToolFailure, match="target_directories contains an empty"):
        check_named_paths(str(project), ["src", entry], "target_directories")


def test_existing_folder_and_file_pass(project: Path) -> None:
    """Existing folders and files pass."""
    check_named_paths(str(project), ["src", "setup.py"], "target_directories")


def test_absolute_path_passes(project: Path) -> None:
    """An absolute path is checked as it is."""
    check_named_paths(str(project), [str(project / "src")], "target_directories")


def test_path_outside_project_passes(project: Path) -> None:
    """A path outside the project is allowed when it exists."""
    (project.parent / "other").mkdir()
    check_named_paths(str(project), ["../other"], "target_directories")


def test_missing_entry_is_named(project: Path) -> None:
    """A missing entry is refused and named."""
    with pytest.raises(ToolFailure) as exc_info:
        check_named_paths(str(project), ["src", "missing"], "target_directories")
    assert str(exc_info.value) == "Error: target_directories not found: missing"


def test_folders_only_refuses_a_file(project: Path) -> None:
    """With folders_only, a file is refused with the folder hint."""
    with pytest.raises(ToolFailure) as exc_info:
        check_named_paths(
            str(project), ["setup.py"], "coverage_source", folders_only=True
        )
    assert str(exc_info.value) == (
        "Error: coverage_source not found or not a folder: setup.py; "
        "name a folder path (package names are not accepted)."
    )


def test_folders_only_passes_a_folder(project: Path) -> None:
    """With folders_only, a folder passes."""
    check_named_paths(str(project), ["src"], "coverage_source", folders_only=True)
