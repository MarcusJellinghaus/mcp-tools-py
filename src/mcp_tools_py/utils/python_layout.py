"""Python files outside the folders the checks cover, for PythonToolkit.verify."""

from collections import Counter
from pathlib import Path, PurePosixPath
from typing import Literal

from mcp_tools_py.utils.project_config import (
    _is_inside,
    _load_pyproject,
    _path_key,
    _read_source_dirs,
    resolve_target_directories,
)
from mcp_tools_py.utils.report_counts import plural
from mcp_tools_py.utils.subprocess_runner import execute_command

LAYOUT_ITEM = "target directories"
_MAX_GROUPS = 5
_HINT = (
    "Name the source folders in [tool.setuptools.packages.find] where, "
    "or list other code folders in [tool.mcp-tools-py] script-directories."
)

_GIT_TIMEOUT = 30  # seconds

_LS_FILES = [
    "git",
    "ls-files",
    "-z",
    "--cached",
    "--others",
    "--exclude-standard",
    "--",
    "*.py",
]


def _is_listed(
    project_dir: Path, rel: str, venv_cache: dict[tuple[str, ...], bool]
) -> bool:
    """Whether rel is outside dotted and venv folders and still on disk.

    Args:
        project_dir: The project root.
        rel: A project-relative POSIX path from git.
        venv_cache: Folder parts mapped to whether the folder holds
            pyvenv.cfg, so each folder is looked up once per listing.

    Returns:
        True when no folder of rel is dotted or holds pyvenv.cfg and the
        file exists.
    """
    folders = PurePosixPath(rel).parts[:-1]
    if any(folder.startswith(".") for folder in folders):
        return False
    for depth in range(1, len(folders) + 1):
        prefix = folders[:depth]
        if prefix not in venv_cache:
            venv_cache[prefix] = project_dir.joinpath(*prefix, "pyvenv.cfg").is_file()
        if venv_cache[prefix]:
            return False
    return (project_dir / rel).is_file()


def list_python_files(project_dir: Path) -> list[str] | None:
    """The project's Python files as git sees them, in POSIX form.

    Tracked files (also those matching .gitignore) plus untracked files
    not ignored. Skips files in dotted folders, in folders containing
    pyvenv.cfg, and files deleted from the working tree.

    Returns:
        Sorted project-relative POSIX paths; None when git is missing,
        project_dir is not a git repository, git fails or times out.
    """
    result = execute_command(
        _LS_FILES, cwd=str(project_dir), timeout_seconds=_GIT_TIMEOUT
    )
    if result.timed_out or result.execution_error or result.return_code != 0:
        return None
    # A set: during a merge, ls-files repeats a conflicted path once per stage.
    paths = sorted({p for p in result.stdout.split("\0") if p})
    venv_cache: dict[tuple[str, ...], bool] = {}
    return [p for p in paths if _is_listed(project_dir, p, venv_cache)]


def _outside_text(paths: list[str]) -> str:
    """Name the files outside the checked folders, grouped by top folder.

    Returns:
        ``"N Python files outside: "`` and the groups sorted by name: a folder
        as ``"<folder>/ (<count>)"``, a root file by its name; the first
        ``_MAX_GROUPS`` shown, then ``"+K more"``.
    """
    groups: Counter[str] = Counter()
    for path in paths:
        parts = PurePosixPath(path).parts
        groups[f"{parts[0]}/" if len(parts) > 1 else parts[0]] += 1
    names = sorted(groups)
    shown = [f"{g} ({groups[g]})" if g.endswith("/") else g for g in names]
    text = ", ".join(shown[:_MAX_GROUPS])
    if len(names) > _MAX_GROUPS:
        text += f", +{len(names) - _MAX_GROUPS} more"
    return f"{plural(len(paths), 'Python file')} outside: {text}"


def layout_verify(
    project_dir: Path,
) -> tuple[Literal["ok", "warning", "error"], str, str | None]:
    """Report the folders the checks cover and the Python files outside them.

    The folders are ruff's: source, test and script-directories folders.
    Without git, only the folders are named.

    Returns:
        ``(status, message, hint)``: ``error`` when no folder resolves;
        ``warning`` with a hint when no configured source folder exists but
        Python files lie outside the folders; else ``ok``.
    """
    dirs = resolve_target_directories(str(project_dir), None, "ruff")
    if isinstance(dirs, str):
        return "error", dirs, None
    files = list_python_files(project_dir) or []
    keys = [_path_key(d) for d in dirs]
    outside = [
        f
        for f in files
        if not any(_is_inside(_path_key(f), k, skips_dot_folders=False) for k in keys)
    ]
    message = ", ".join(dirs)
    if outside:
        message += f"; {_outside_text(outside)}"
    sources = [
        s
        for s in _read_source_dirs(_load_pyproject(str(project_dir)), [])
        if (project_dir / s).is_dir()
    ]
    if outside and not sources:
        return "warning", message, _HINT
    return "ok", message, None
