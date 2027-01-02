"""Rename a module-level symbol with rope."""

from __future__ import annotations

from pathlib import Path

from mcp_tools_py.refactoring.rope_tools import (
    RopeOutcome,
    _collect_existing_paths,
    _find_symbol_offset,
    _format_changes,
    _raise_unless_done,
    _run_rope_subprocess,
    _symbol_not_found,
    _with_rope_project,
)
from mcp_tools_py.utils.tool_wrapper import ToolFailure


def _rename_symbol_impl(
    project_dir: Path,
    file_path: str,
    symbol_name: str,
    new_name: str,
    dry_run: bool,
) -> RopeOutcome:
    """Inner implementation of rename_symbol — runs inside a subprocess.

    Returns:
        `refused` when the symbol is not found, `failed` when rope raises,
        else `done` with the report or dry-run preview.
    """
    import rope.refactor.rename

    abs_path = project_dir / file_path
    source_text = abs_path.read_text(encoding="utf-8")

    offset = _find_symbol_offset(source_text, symbol_name)
    if offset is None:
        return RopeOutcome(
            "refused", _symbol_not_found(source_text, symbol_name, file_path)
        )

    try:
        with _with_rope_project(project_dir) as project:
            source_resource = project.get_resource(file_path)
            renamer = rope.refactor.rename.Rename(project, source_resource, offset)
            changes = renamer.get_changes(new_name)

            if dry_run:
                return RopeOutcome(
                    "done",
                    "[DRY RUN] rename_symbol preview:\n"
                    f"{_format_changes(changes, dry_run=True)}",
                )

            pre_existing = _collect_existing_paths(changes)
            project.do(changes)
            return RopeOutcome(
                "done",
                "rename_symbol completed successfully.\n"
                f"{_format_changes(changes, dry_run=False, pre_existing=pre_existing)}",
            )

    except Exception as exc:  # noqa: BLE001  # rope can raise anything
        return RopeOutcome("failed", f"Error renaming '{symbol_name}': {exc}")


def rename_symbol(
    project_dir: Path,
    file_path: str,
    symbol_name: str,
    new_name: str,
    dry_run: bool = False,
    timeout: int = 120,
) -> str:
    """Rename a symbol and update all references project-wide.

    Returns:
        The rename report, or the dry-run preview.

    Raises:
        ToolFailure: the file does not exist, or the rename was not
            carried out.
    """
    abs_path = project_dir / file_path
    if not abs_path.exists():
        raise ToolFailure(f"Error: file not found: {file_path}")

    outcome = _run_rope_subprocess(
        "rename_symbol",
        {
            "project_dir": str(project_dir),
            "file_path": file_path,
            "symbol_name": symbol_name,
            "new_name": new_name,
            "dry_run": dry_run,
        },
        timeout=timeout,
    )
    return _raise_unless_done(outcome)
