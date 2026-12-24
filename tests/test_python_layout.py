"""Tests for utils/python_layout.py."""

import shutil
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from mcp_tools_py.utils.python_layout import layout_verify, list_python_files
from mcp_tools_py.utils.subprocess_runner import CommandResult

needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")


def _git(root: Path, *args: str) -> None:
    """Run git in root; init and add only, so no git identity is needed."""
    git = shutil.which("git")
    assert git is not None
    subprocess.run([git, *args], cwd=root, check=True, capture_output=True)


def _write(root: Path, rel: str, text: str = "") -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@needs_git
def test_lists_tracked_and_untracked_files(tmp_path: Path) -> None:
    """Untracked and added files are listed sorted, in POSIX form; non-.py are not."""
    _git(tmp_path, "init")
    _write(tmp_path, "server.py")
    _write(tmp_path, "tests/ok.py")
    _write(tmp_path, "README.md")
    _git(tmp_path, "add", "tests/ok.py")

    assert list_python_files(tmp_path) == ["server.py", "tests/ok.py"]


@needs_git
def test_filters_ignored_venv_and_deleted_files(tmp_path: Path) -> None:
    """Ignored, dotted-folder, venv and deleted files are skipped; forced adds kept."""
    _git(tmp_path, "init")
    _write(tmp_path, ".gitignore", "ignored.py\nkept.py\n")
    _write(tmp_path, "ignored.py")
    _write(tmp_path, "kept.py")
    _git(tmp_path, "add", "-f", "kept.py")
    _write(tmp_path, ".venv/lib/x.py")
    _write(tmp_path, ".github/s.py")
    _write(tmp_path, "venv/pyvenv.cfg", "home = /usr/bin\n")
    _write(tmp_path, "venv/lib/y.py")
    _write(tmp_path, "gone.py")
    _git(tmp_path, "add", "gone.py")
    (tmp_path / "gone.py").unlink()

    assert list_python_files(tmp_path) == ["kept.py"]


@needs_git
def test_not_a_repo_is_none(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A folder outside any git repository gives None."""
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    _write(tmp_path, "server.py")

    assert list_python_files(tmp_path) is None


_SRC_PYPROJECT = '[tool.setuptools.packages.find]\nwhere = ["src"]\n'


@needs_git
def test_root_file_without_source_folder_is_warning(tmp_path: Path) -> None:
    """Without a source folder, a root file the checks skip is a warning."""
    _git(tmp_path, "init")
    _write(tmp_path, "pyproject.toml", '[project]\nname = "x"\n')
    _write(tmp_path, "server.py", "x: int = 'a'\n")
    _write(tmp_path, "tests/ok.py")

    status, message, hint = layout_verify(tmp_path)

    assert (status, message) == ("warning", "tests; 1 Python file outside: server.py")
    assert hint is not None
    assert "packages.find" in hint
    assert "script-directories" in hint


@needs_git
def test_src_and_tools_is_ok_and_names_outside_files(tmp_path: Path) -> None:
    """Outside files are grouped by top folder, sorted and capped at five groups."""
    _git(tmp_path, "init")
    _write(tmp_path, "pyproject.toml", _SRC_PYPROJECT)
    _write(tmp_path, "src/pkg/a.py")
    _write(tmp_path, "tools/b.py")
    _write(tmp_path, "tools/c.py")
    for n in range(1, 6):
        _write(tmp_path, f"z{n}.py")

    assert layout_verify(tmp_path) == (
        "ok",
        "src; 7 Python files outside: tools/ (2), z1.py, z2.py, z3.py, z4.py, +1 more",
        None,
    )


@needs_git
def test_venv_files_are_not_reported_outside(tmp_path: Path) -> None:
    """Files in a folder holding pyvenv.cfg, and below it, are not outside files."""
    _git(tmp_path, "init")
    _write(tmp_path, "pyproject.toml", _SRC_PYPROJECT)
    _write(tmp_path, "src/pkg/a.py")
    _write(tmp_path, "env/pyvenv.cfg", "home = /usr/bin\n")
    _write(tmp_path, "env/lib/x.py")
    _write(tmp_path, "env/lib/site/y.py")
    _write(tmp_path, "tools/b.py")

    assert layout_verify(tmp_path) == (
        "ok",
        "src; 1 Python file outside: tools/ (1)",
        None,
    )


@needs_git
def test_script_directories_are_covered(tmp_path: Path) -> None:
    """Folders in script-directories are listed and cover their files."""
    _git(tmp_path, "init")
    _write(
        tmp_path,
        "pyproject.toml",
        _SRC_PYPROJECT + '\n[tool.mcp-tools-py]\nscript-directories = ["tools"]\n',
    )
    _write(tmp_path, "src/pkg/a.py")
    _write(tmp_path, "tools/x.py")

    assert layout_verify(tmp_path) == ("ok", "src, tools", None)


@needs_git
def test_flat_layout_has_nothing_outside(tmp_path: Path) -> None:
    """A source folder of ``.`` covers every file."""
    _git(tmp_path, "init")
    _write(
        tmp_path, "pyproject.toml", '[tool.setuptools.packages.find]\nwhere = ["."]\n'
    )
    _write(tmp_path, "server.py")
    _write(tmp_path, "tests/t.py")

    assert layout_verify(tmp_path) == ("ok", "., tests", None)


def test_no_folder_is_error(tmp_path: Path) -> None:
    """No source or test folder on disk gives the resolver's error."""
    _write(tmp_path, "pyproject.toml", _SRC_PYPROJECT)

    status, message, hint = layout_verify(tmp_path)

    assert status == "error"
    assert message.startswith("Error resolving target directories:")
    assert hint is None


@needs_git
def test_not_a_repo_shows_only_folders(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Outside a git repository only the folders are named."""
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    _write(tmp_path, "pyproject.toml", _SRC_PYPROJECT)
    _write(tmp_path, "src/pkg/a.py")
    _write(tmp_path, "server.py")

    assert layout_verify(tmp_path) == ("ok", "src", None)


def test_git_not_installed_shows_only_folders(tmp_path: Path) -> None:
    """When git can't run, only the folders are named."""
    _write(tmp_path, "pyproject.toml", _SRC_PYPROJECT)
    _write(tmp_path, "src/pkg/a.py")
    _write(tmp_path, "server.py")
    failed = CommandResult(
        return_code=1,
        stdout="",
        stderr="",
        timed_out=False,
        execution_error="git not found",
    )

    with patch("mcp_tools_py.utils.python_layout.execute_command", return_value=failed):
        assert layout_verify(tmp_path) == ("ok", "src", None)
