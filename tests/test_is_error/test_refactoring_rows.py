"""isError rows of the rope and jedi tools, through a real client session."""

import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from tests.test_is_error._session import call_tool


def _project(root: Path) -> Path:
    """A package with one module defining two symbols and one consumer."""
    pkg = root / "pkg"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "foo.py").write_text(
        "def my_func():\n    return 42\n\n\nclass MyClass:\n    pass\n",
        encoding="utf-8",
    )
    (pkg / "bar.py").write_text(
        "from pkg.foo import my_func\n\nX = my_func()\n", encoding="utf-8"
    )
    return root


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("name", "args", "expected"),
    [
        (
            "move_symbol",
            {
                "source_file": "pkg/foo.py",
                "symbol_names": ["my_func"],
                "dest_file": "pkg/baz.py",
            },
            "move_symbol completed successfully.",
        ),
        (
            "move_symbol",
            {
                "source_file": "pkg/foo.py",
                "symbol_names": ["my_func"],
                "dest_file": "pkg/baz.py",
                "dry_run": True,
            },
            "[DRY RUN] move_symbol preview:",
        ),
        (
            "rename_symbol",
            {"file": "pkg/foo.py", "symbol_name": "my_func", "new_name": "other"},
            "rename_symbol completed successfully.",
        ),
        (
            "rename_symbol",
            {
                "file": "pkg/foo.py",
                "symbol_name": "my_func",
                "new_name": "other",
                "dry_run": True,
            },
            "[DRY RUN] rename_symbol preview:",
        ),
        (
            "move_module",
            {"source_module": "pkg/foo.py", "dest_package": "pkg/sub"},
            "move_module completed successfully.",
        ),
        (
            "move_module",
            {"source_module": "pkg/foo.py", "dest_package": "pkg/sub", "dry_run": True},
            "[DRY RUN] move_module preview:",
        ),
    ],
    ids=[
        "move-symbol",
        "move-symbol-dry-run",
        "rename",
        "rename-dry-run",
        "move-module",
        "move-module-dry-run",
    ],
)
async def test_refactoring_done_is_not_an_error(
    tmp_path: Path, name: str, args: dict[str, Any], expected: str
) -> None:
    """A refactoring carried out, or previewed, is a normal reply."""
    is_error, text = await call_tool(_project(tmp_path), name, args)
    assert not is_error, text
    assert expected in text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("name", "args", "expected"),
    [
        (
            "move_symbol",
            {
                "source_file": "pkg/foo.py",
                "symbol_names": ["nope"],
                "dest_file": "pkg/baz.py",
            },
            "Symbol 'nope' not found",
        ),
        (
            "rename_symbol",
            {"file": "pkg/foo.py", "symbol_name": "nope", "new_name": "other"},
            "Symbol 'nope' not found",
        ),
        (
            "move_symbol",
            {
                "source_file": "pkg/missing.py",
                "symbol_names": ["x"],
                "dest_file": "pkg/baz.py",
            },
            "Error: file not found: pkg/missing.py",
        ),
        (
            "rename_symbol",
            {"file": "pkg/missing.py", "symbol_name": "x", "new_name": "y"},
            "Error: file not found: pkg/missing.py",
        ),
        (
            "move_module",
            {"source_module": "pkg/missing.py", "dest_package": "pkg/sub"},
            "Error: file not found: pkg/missing.py",
        ),
        (
            "move_symbol",
            {
                "source_file": "pkg/foo.py",
                "symbol_names": ["my_func"],
                "dest_file": "pkg/bar.py",
            },
            "Name collision",
        ),
    ],
    ids=[
        "move-unknown-symbol",
        "rename-unknown-symbol",
        "move-missing-file",
        "rename-missing-file",
        "move-module-missing-file",
        "collision",
    ],
)
async def test_refactoring_not_carried_out_is_an_error(
    tmp_path: Path, name: str, args: dict[str, Any], expected: str
) -> None:
    """A refactoring that was not carried out is an MCP error."""
    project = _project(tmp_path)
    (project / "pkg" / "bar.py").write_text(
        "def my_func():\n    pass\n", encoding="utf-8"
    )
    is_error, text = await call_tool(project, name, args)
    assert is_error
    assert expected in text
    assert not (project / "pkg" / "baz.py").exists()


_GIT = shutil.which("git")


@pytest.mark.asyncio
@pytest.mark.skipif(_GIT is None, reason="git is not installed")
async def test_move_module_of_untracked_file_is_an_error(tmp_path: Path) -> None:
    """Rope cannot `git mv` an untracked file, so the move is refused."""
    assert _GIT is not None
    project = _project(tmp_path)
    subprocess.run([_GIT, "init"], cwd=project, capture_output=True, check=True)
    is_error, text = await call_tool(
        project,
        "move_module",
        {"source_module": "pkg/foo.py", "dest_package": "pkg/sub"},
    )
    assert is_error
    assert "not tracked by git" in text
    assert (project / "pkg" / "foo.py").exists()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("name", "args", "expected"),
    [
        ("list_symbols", {"file": "pkg/foo.py"}, "Symbols in pkg/foo.py:"),
        ("list_symbols", {"file": "pkg/__init__.py"}, "No symbols found in"),
        (
            "find_references",
            {"file": "pkg/foo.py", "symbol_name": "my_func"},
            "References to 'my_func'",
        ),
    ],
    ids=["list-symbols", "list-symbols-empty-module", "find-references"],
)
async def test_jedi_lookup_is_not_an_error(
    tmp_path: Path, name: str, args: dict[str, Any], expected: str
) -> None:
    """Symbols or references listed, or none in the module, is a normal reply."""
    is_error, text = await call_tool(_project(tmp_path), name, args)
    assert not is_error, text
    assert expected in text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("name", "args", "expected"),
    [
        (
            "list_symbols",
            {"file": "pkg/missing.py"},
            "Error: file not found: pkg/missing.py",
        ),
        (
            "find_references",
            {"file": "pkg/missing.py", "symbol_name": "x"},
            "Error: file not found: pkg/missing.py",
        ),
        (
            "find_references",
            {"file": "pkg/foo.py", "symbol_name": "nope"},
            "Symbol 'nope' not found in pkg/foo.py.",
        ),
    ],
    ids=["list-symbols-missing-file", "find-missing-file", "find-unknown-symbol"],
)
async def test_jedi_lookup_not_delivered_is_an_error(
    tmp_path: Path, name: str, args: dict[str, Any], expected: str
) -> None:
    """A lookup that cannot deliver is an MCP error."""
    is_error, text = await call_tool(_project(tmp_path), name, args)
    assert is_error
    assert expected in text
