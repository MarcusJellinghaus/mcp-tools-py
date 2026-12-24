"""Tests for utils/python_layout.py."""

import shutil
import subprocess
from pathlib import Path

import pytest

from mcp_tools_py.utils.python_layout import list_python_files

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
