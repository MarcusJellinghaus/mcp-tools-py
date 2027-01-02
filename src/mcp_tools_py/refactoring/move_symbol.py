"""Move top-level symbols to another module with rope."""

from __future__ import annotations

import ast
import logging
import time
from collections.abc import Callable
from pathlib import Path

from mcp_tools_py.refactoring.rope_tools import (
    RopeOutcome,
    _collect_existing_paths,
    _find_symbol_offset,
    _format_changes,
    _get_top_level_symbols,
    _run_rope_subprocess,
    _symbol_not_found,
    _with_rope_project,
)
from mcp_tools_py.utils.tool_wrapper import ToolFailure

logger = logging.getLogger(__name__)

# A just-killed child may still hold file handles on Windows.
_CLEANUP_RETRIES = 5
_CLEANUP_RETRY_DELAY = 0.2


def _ensure_parents(dest_path: Path, project_dir: Path) -> None:
    """Create parent directories and __init__.py files for a destination."""
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    # Walk up from the dest parent to find package dirs that need __init__.py
    current = dest_path.parent
    while current != current.parent and current != project_dir:
        init_file = current / "__init__.py"
        if init_file.exists():
            break  # reached an existing package boundary
        init_file.write_text("", encoding="utf-8")
        current = current.parent


def _module_dotted(project_dir: Path, rel_file: str) -> str:
    """Return the dotted module name of rel_file, from its package root.

    Returns:
        E.g. `mcp_tools_py.x` for `src/mcp_tools_py/x.py`.
    """
    path = project_dir / rel_file
    parts = [] if path.name == "__init__.py" else [path.stem]
    current = path.parent
    while current != project_dir and (current / "__init__.py").exists():
        parts.insert(0, current.name)
        current = current.parent
    return ".".join(parts)


def _string_ref_lines(
    project_dir: Path, source_file: str, names: list[str]
) -> list[str]:
    """List string literals that refer to moved names; nothing is rewritten.

    Returns:
        Report lines, or [] when there are no hits.
    """
    module = _module_dotted(project_dir, source_file)
    targets = [f"{module}.{name}" for name in names]
    with _with_rope_project(project_dir) as project:
        rels = sorted(r.path for r in project.get_python_files())
    hits: list[str] = []
    for rel in rels:
        try:
            tree = ast.parse((project_dir / rel).read_text(encoding="utf-8"))
        except (SyntaxError, ValueError, UnicodeDecodeError, OSError):
            continue
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Constant) and isinstance(node.value, str)):
                continue
            s = node.value
            if any(s == t or s.startswith(t + ".") for t in targets):
                hits.append(f"  {rel}:{node.lineno}: {s!r} (not rewritten)")
    if not hits:
        return []
    return ["String references to moved names (not rewritten):", *hits]


def _read_symbols(path: Path) -> list[str]:
    """Return top-level symbol names of path, or [] if it can't be read.

    Returns:
        Names of top-level functions, classes, and assigned variables.
    """
    try:
        return _get_top_level_symbols(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return []


def _split_moved(
    project_dir: Path, source_file: str, dest_file: str, names: list[str]
) -> tuple[list[str], list[str]]:
    """Split names into those now in dest (and gone from source) and the rest.

    Returns:
        (moved, not_moved), each in the order of `names`.
    """
    src_syms = _read_symbols(project_dir / source_file)
    dst_syms = _read_symbols(project_dir / dest_file)
    moved = [n for n in names if n not in src_syms and n in dst_syms]
    not_moved = [n for n in names if n not in moved]
    return moved, not_moved


def _missing_paths(project_dir: Path, dest_file: str) -> list[Path]:
    """Return the destination and its missing parents/__init__.py files.

    Returns:
        Absolute paths that don't exist yet, deepest first, each dir's
        __init__.py before the dir itself.
    """
    abs_dest = project_dir / dest_file
    paths = [abs_dest] if not abs_dest.exists() else []
    current = abs_dest.parent
    while current != project_dir and current.is_relative_to(project_dir):
        for path in (current / "__init__.py", current):
            if not path.exists():
                paths.append(path)
        current = current.parent
    return paths


def _retry_on_permission_error(action: Callable[[], None], path: Path) -> None:
    """Run action, retrying briefly while Windows still holds a handle."""
    for attempt in range(_CLEANUP_RETRIES):
        try:
            action()
            return
        except PermissionError as exc:
            if attempt == _CLEANUP_RETRIES - 1:
                logger.warning("Could not remove %s: %s", path, exc)
                return
            time.sleep(_CLEANUP_RETRY_DELAY)


def _remove_new_paths(paths: list[Path]) -> None:
    """Remove snapshotted paths that now exist: files, then empty dirs."""
    for path in paths:
        if path.is_file():
            _retry_on_permission_error(path.unlink, path)
        elif path.is_dir() and not any(path.iterdir()):
            _retry_on_permission_error(path.rmdir, path)


def _remove_self_imports(dest_path: Path, dest_module_dotted: str) -> list[str]:
    """Remove import lines that reference the destination module itself.

    After rope moves symbols, it may insert imports in the destination file
    that reference the destination module itself. These are always invalid
    Python and are rope artifacts.

    Args:
        dest_path: Absolute path to the destination file.
        dest_module_dotted: Dotted module name (e.g. "pkg.sub.module").

    Returns:
        List of removed import lines (for reporting).
    """
    lines = dest_path.read_text(encoding="utf-8").splitlines(keepends=True)
    removed: list[str] = []
    kept: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped == f"import {dest_module_dotted}" or stripped.startswith(
            f"from {dest_module_dotted} import "
        ):
            removed.append(stripped)
        else:
            kept.append(line)
    if removed:
        dest_path.write_text("".join(kept), encoding="utf-8")
    return removed


def _check_move_request(
    project_dir: Path, source_file: str, symbol_names: list[str], dest_file: str
) -> RopeOutcome | None:
    """Validate the whole request before anything is created (all-or-nothing).

    Returns:
        A `refused` outcome for duplicate names, missing symbols or name
        collisions, else None.
    """
    abs_source = project_dir / source_file
    abs_dest = project_dir / dest_file

    # 1a. Duplicate check
    if len(symbol_names) != len(set(symbol_names)):
        seen: set[str] = set()
        dupes: list[str] = []
        for name in symbol_names:
            if name in seen:
                dupes.append(name)
            seen.add(name)
        return RopeOutcome("refused", f"Duplicate symbol names: {', '.join(dupes)}")

    source_text = abs_source.read_text(encoding="utf-8")

    # 1b. Existence check
    for name in symbol_names:
        offset = _find_symbol_offset(source_text, name)
        if offset is None:
            return RopeOutcome(
                "refused", _symbol_not_found(source_text, name, source_file)
            )

    # 1c. Collision check
    if abs_dest.exists():
        dest_text = abs_dest.read_text(encoding="utf-8")
        dest_symbols = _get_top_level_symbols(dest_text)
        for name in symbol_names:
            if name in dest_symbols:
                return RopeOutcome(
                    "refused",
                    f"Name collision: '{name}' already exists in {dest_file}. "
                    f"Rename the symbol in the destination first.",
                )

    return None


def _dry_run_text(
    project_dir: Path,
    source_file: str,
    symbol_names: list[str],
    moved_names: list[str],
    all_change_lines: list[str],
    diffs: list[str],
) -> str:
    """Build the dry-run preview report.

    Returns:
        The preview text, with the diffs and review notes.
    """
    symbols_str = ", ".join(reversed(moved_names))
    combined = "\n".join(line for line in all_change_lines if line)
    dry_lines = [
        "[DRY RUN] move_symbol preview:",
        f"  Symbols: {symbols_str}",
        combined,
        "Diffs (each computed against the unmodified source;"
        " diffs touching the same file can overlap):",
        *diffs,
        *_string_ref_lines(project_dir, source_file, symbol_names),
        "Note: Self-referencing imports of the destination module"
        " shown in a diff are removed in the real run.",
        "Note: Imports are absolute \u2014 review and convert to relative where applicable.",
        "Note: Review symbol order and imports in all affected files.",
    ]
    return "\n".join(line for line in dry_lines if line)


def _result_text(
    project_dir: Path,
    source_file: str,
    dest_file: str,
    symbol_names: list[str],
    moved_names: list[str],
    all_change_lines: list[str],
    removed_imports: list[str],
) -> str:
    """Build the report of a completed move.

    Returns:
        The report text, with removed self-imports and review notes.
    """
    moved_str = ", ".join(reversed(moved_names))
    combined = "\n".join(line for line in all_change_lines if line)
    result_lines = [
        "move_symbol completed successfully.",
        f"  Moved: {moved_str} (from {source_file} \u2192 {dest_file})",
        combined,
    ]
    for imp in removed_imports:
        result_lines.append(
            f"  Self-referencing import removed from {dest_file}: {imp}"
        )
    result_lines.extend(_string_ref_lines(project_dir, source_file, symbol_names))
    result_lines.append(
        "Note: Imports are absolute \u2014 review and convert to relative where applicable."
    )
    result_lines.append("Note: Review symbol order and imports in all affected files.")
    return "\n".join(line for line in result_lines if line)


def _move_symbol_impl(
    project_dir: Path,
    source_file: str,
    symbol_names: list[str],
    dest_file: str,
    dry_run: bool,
) -> RopeOutcome:
    """Inner implementation of move_symbol — runs inside a subprocess.

    Returns:
        `refused` when validation stops the move, `failed` when rope
        raises, else `done` with the report or dry-run preview.
    """
    import rope.refactor.move

    abs_source = project_dir / source_file
    abs_dest = project_dir / dest_file

    refused = _check_move_request(project_dir, source_file, symbol_names, dest_file)
    if refused:
        return refused

    # --- Create destination if needed (once) ---
    # Leftovers are removed by the parent process (move_symbol).
    if not dry_run:
        _ensure_parents(abs_dest, project_dir)
        if not abs_dest.exists():
            abs_dest.write_text("", encoding="utf-8")
    else:
        if not abs_dest.exists():
            _ensure_parents(abs_dest, project_dir)
            abs_dest.write_text("", encoding="utf-8")

    # --- Move each symbol in reverse order ---
    all_change_lines: list[str] = []
    moved_names: list[str] = []
    diffs: list[str] = []

    try:
        for name in reversed(symbol_names):
            # Re-read source each iteration (rope modifies it)
            source_text = abs_source.read_text(encoding="utf-8")
            offset = _find_symbol_offset(source_text, name)

            with _with_rope_project(project_dir) as project:
                source_resource = project.get_resource(source_file)
                dest_resource = project.get_resource(dest_file)
                mover = rope.refactor.move.create_move(project, source_resource, offset)
                changes = mover.get_changes(dest_resource)

                if dry_run:
                    all_change_lines.append(_format_changes(changes, dry_run=True))
                    diffs.append(f"Diff for {name}:\n{changes.get_description()}")
                else:
                    pre_existing = _collect_existing_paths(changes)
                    project.do(changes)
                    all_change_lines.append(
                        _format_changes(
                            changes, dry_run=False, pre_existing=pre_existing
                        )
                    )
            moved_names.append(name)

        if dry_run:
            return RopeOutcome(
                "done",
                _dry_run_text(
                    project_dir,
                    source_file,
                    symbol_names,
                    moved_names,
                    all_change_lines,
                    diffs,
                ),
            )

        # Remove self-referencing imports from destination
        dest_module_dotted = dest_file.replace("/", ".").removesuffix(".py")
        removed_imports = _remove_self_imports(abs_dest, dest_module_dotted)
        return RopeOutcome(
            "done",
            _result_text(
                project_dir,
                source_file,
                dest_file,
                symbol_names,
                moved_names,
                all_change_lines,
                removed_imports,
            ),
        )

    except Exception as exc:  # noqa: BLE001  # rope can raise anything
        msg = f"Error moving symbol: {exc}"
        if isinstance(exc, AttributeError):
            msg += (
                "\nHint: rope could not analyze the source module. "
                "Try moving the symbols individually, or move the file manually."
            )
        return RopeOutcome("failed", msg)


def move_symbol(
    project_dir: Path,
    source_file: str,
    symbol_names: list[str],
    dest_file: str,
    dry_run: bool = False,
    timeout: int = 120,
) -> str:
    """Move top-level symbols to another module. Updates imports project-wide.

    Returns:
        The move report, or the dry-run preview.

    Raises:
        ToolFailure: the source file does not exist, or the move was not
            carried out. When rope failed mid-way, the message lists the
            symbols moved and not moved.
    """
    abs_source = project_dir / source_file
    if not abs_source.exists():
        raise ToolFailure(f"Error: file not found: {source_file}")

    # Snapshot before the child runs: cleanup must happen here, since a
    # killed child cannot clean up after itself.
    snapshot = _missing_paths(project_dir, dest_file)
    outcome = _run_rope_subprocess(
        "move_symbol",
        {
            "project_dir": str(project_dir),
            "source_file": source_file,
            "symbol_names": symbol_names,
            "dest_file": dest_file,
            "dry_run": dry_run,
        },
        timeout=timeout,
    )
    if dry_run:
        _remove_new_paths(snapshot)
        if outcome.status != "done":
            raise ToolFailure(outcome.text)
        return outcome.text
    if outcome.status == "done":
        return outcome.text

    moved, not_moved = _split_moved(project_dir, source_file, dest_file, symbol_names)
    if not moved:
        _remove_new_paths(snapshot)
    text = outcome.text
    if outcome.status == "failed":
        text += (
            "\nRope changes cannot be rolled back."
            f"\n  Moved: {', '.join(moved) or '(none)'}"
            f"\n  Not moved: {', '.join(not_moved) or '(none)'}"
            "\nThe state of the symbol in flight is uncertain; check `git diff`."
        )
    raise ToolFailure(text)
