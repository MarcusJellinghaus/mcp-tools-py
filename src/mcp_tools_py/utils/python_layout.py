"""Python files outside the folders the checks cover, for PythonToolkit.verify."""

from pathlib import Path, PurePosixPath

from mcp_tools_py.utils.subprocess_runner import execute_command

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


def _is_listed(project_dir: Path, rel: str) -> bool:
    """Whether rel is outside dotted and venv folders and still on disk.

    Returns:
        True when no folder of rel is dotted or holds pyvenv.cfg and the
        file exists.
    """
    folders = PurePosixPath(rel).parts[:-1]
    if any(folder.startswith(".") for folder in folders):
        return False
    for depth in range(1, len(folders) + 1):
        if project_dir.joinpath(*folders[:depth], "pyvenv.cfg").is_file():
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
    return [p for p in paths if _is_listed(project_dir, p)]
