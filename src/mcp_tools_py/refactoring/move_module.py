"""Move a module to another package with rope."""

from __future__ import annotations

import logging
from pathlib import Path

from mcp_tools_py.refactoring.rope_tools import (
    RopeOutcome,
    _collect_existing_paths,
    _format_changes,
    _raise_unless_done,
    _run_rope_subprocess,
    _with_rope_project,
)
from mcp_tools_py.utils.subprocess_runner import execute_command
from mcp_tools_py.utils.tool_wrapper import ToolFailure

logger = logging.getLogger(__name__)


def _cleanup_empty_dirs(directory: Path, stop_at: Path) -> None:
    """Remove empty __init__.py files and directories created during dry run."""
    current = directory
    while current != stop_at and current.is_relative_to(stop_at):
        init_file = current / "__init__.py"
        if init_file.exists() and init_file.read_text(encoding="utf-8") == "":
            # Only remove if the directory has no other content
            contents = list(current.iterdir())
            if contents == [init_file]:
                init_file.unlink()
                current.rmdir()
            else:
                break
        current = current.parent


def _cleanup_package(abs_pkg: Path, project_dir: Path) -> None:
    """Remove a package directory created temporarily for dry-run preview."""
    init_file = abs_pkg / "__init__.py"
    if init_file.exists() and init_file.read_text(encoding="utf-8") == "":
        contents = list(abs_pkg.iterdir())
        if contents == [init_file]:
            init_file.unlink()
            abs_pkg.rmdir()
            _cleanup_empty_dirs(abs_pkg.parent, project_dir)


def _is_git_repo(project_dir: Path) -> bool:
    """Check if project_dir is inside a git repository.

    Returns:
        True if `git rev-parse --git-dir` succeeds in `project_dir`;
        False if git is missing or times out.
    """
    result = execute_command(
        ["git", "rev-parse", "--git-dir"],
        cwd=str(project_dir),
        timeout_seconds=5,
    )
    return result.return_code == 0


def _is_git_tracked(project_dir: Path, file_path: str) -> bool:
    """Check if a file is tracked by git (staged or committed).

    Returns:
        True if `git ls-files --error-unmatch` finds the file; also True
        (assume tracked) if git is missing or times out.
    """
    result = execute_command(
        ["git", "ls-files", "--error-unmatch", file_path],
        cwd=str(project_dir),
        timeout_seconds=5,
    )
    return (
        result.return_code == 0
        or result.timed_out
        or result.execution_error is not None
    )


def _move_module_impl(
    project_dir: Path,
    source_module: str,
    dest_package: str,
    dry_run: bool,
) -> RopeOutcome:
    """Inner implementation of move_module — runs inside a subprocess.

    Returns:
        `refused` for an untracked file inside a git repo, `failed` when
        rope raises or leaves the file in place, else `done` with the
        report or dry-run preview.
    """
    import rope.refactor.move

    abs_dest_pkg = project_dir / dest_package
    abs_source = project_dir / source_module
    created_pkg_for_dry_run = False

    # Rope assumes all files are under version control when a VCS is detected.
    # Inside git repos it delegates file moves to 'git mv', which fails
    # silently on untracked files (rope.base.fscommands._execute ignores
    # the return code). The result: imports are rewritten but the file
    # stays in place. Pre-check here to give an actionable error.
    # See: https://github.com/python-rope/rope/blob/master/docs/library.rst
    #      ("File System Commands" section)
    if (
        not dry_run
        and _is_git_repo(project_dir)
        and not _is_git_tracked(project_dir, source_module)
    ):
        return RopeOutcome(
            "refused",
            f"Error: {source_module} is not tracked by git. "
            f"Rope uses 'git mv' to move files in git repositories and "
            f"cannot move untracked files. "
            f"Run 'git add {source_module}' first, then retry move_module.",
        )

    if not abs_dest_pkg.exists():
        abs_dest_pkg.mkdir(parents=True, exist_ok=True)
        (abs_dest_pkg / "__init__.py").write_text("", encoding="utf-8")
        if dry_run:
            created_pkg_for_dry_run = True

    try:
        with _with_rope_project(project_dir) as project:
            source_resource = project.get_resource(source_module)
            dest_resource = project.get_resource(dest_package)

            mover = rope.refactor.move.create_move(project, source_resource)
            changes = mover.get_changes(dest_resource)

            if dry_run:
                try:
                    return RopeOutcome(
                        "done",
                        "[DRY RUN] move_module preview:\n"
                        f"{_format_changes(changes, dry_run=True)}",
                    )
                finally:
                    if created_pkg_for_dry_run:
                        _cleanup_package(abs_dest_pkg, project_dir)

            pre_existing = _collect_existing_paths(changes)
            project.do(changes)
            change_lines = _format_changes(
                changes, dry_run=False, pre_existing=pre_existing
            )

            # Verify the file was actually moved
            source_name = Path(source_module).name
            expected_dest = abs_dest_pkg / source_name
            if abs_source.exists() and not expected_dest.exists():
                logger.warning(
                    "move_module: rope rewrote imports but did not move %s to %s",
                    source_module,
                    dest_package,
                )
                return RopeOutcome(
                    "failed",
                    f"WARNING: Imports were rewritten but {source_module} "
                    f"was not moved to {dest_package}/{source_name}. "
                    f"Move the file manually and verify imports.\n"
                    f"{change_lines}",
                )

            return RopeOutcome(
                "done", f"move_module completed successfully.\n{change_lines}"
            )

    except Exception as exc:  # noqa: BLE001  # rope can raise anything
        if created_pkg_for_dry_run:
            _cleanup_package(abs_dest_pkg, project_dir)
        msg = f"Error moving module '{source_module}': {exc}"
        if isinstance(exc, AttributeError):
            msg += (
                "\nHint: rope could not analyze the source module. "
                "Try move_symbol, or move the file manually."
            )
        return RopeOutcome("failed", msg)


def move_module(
    project_dir: Path,
    source_module: str,
    dest_package: str,
    dry_run: bool = False,
    timeout: int = 120,
) -> str:
    """Move an entire module to a new package. Updates all references.

    Returns:
        The move report, or the dry-run preview.

    Raises:
        ToolFailure: the source file does not exist, or the module was not
            moved (refused, rope failed, or the file stayed in place).
    """
    abs_source = project_dir / source_module
    if not abs_source.exists():
        raise ToolFailure(f"Error: file not found: {source_module}")

    outcome = _run_rope_subprocess(
        "move_module",
        {
            "project_dir": str(project_dir),
            "source_module": source_module,
            "dest_package": dest_package,
            "dry_run": dry_run,
        },
        timeout=timeout,
    )
    return _raise_unless_done(outcome)
