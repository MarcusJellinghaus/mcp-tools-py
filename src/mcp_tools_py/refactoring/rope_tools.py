"""Rope-based refactoring operations (move, rename).

Public functions (rename_symbol, move_symbol, move_module) run rope in
an isolated subprocess via rope_cli.py, so a timeout can kill it and
rope's project state stays out of the server process.  The _*_impl
helpers contain the actual rope logic and are called directly only from
the CLI entry point or tests.
"""

from __future__ import annotations

import ast
import json
import logging
import os
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Literal, NamedTuple, get_args

from mcp_tools_py.utils.subprocess_runner import execute_command
from mcp_tools_py.utils.tool_wrapper import ToolFailure

if TYPE_CHECKING:
    # rope and igittigitt are heavy imports pulled in only when a refactoring
    # operation actually runs (inside the rope_cli subprocess). Importing them
    # eagerly would slow MCP server startup with no benefit, so the runtime
    # imports live inside the functions below; these are type-checking only.
    from rope.base.change import ChangeSet
    from rope.base.project import Project

logger = logging.getLogger(__name__)

_DEFAULT_IGNORED = [
    ".ropeproject",
    "__pycache__",
    "*.pyc",
    ".git",
    "node_modules",
    ".venv",
    "venv",
    ".tox",
    "build",
    "dist",
    ".mypy_cache",
    ".pytest_cache",
    ".eggs",
    "*.egg-info",
]

# A just-killed child may still hold file handles on Windows.
_CLEANUP_RETRIES = 5
_CLEANUP_RETRY_DELAY = 0.2

RopeStatus = Literal["done", "refused", "failed"]


class RopeOutcome(NamedTuple):
    """Result of one rope operation.

    `done`: the refactoring (or its dry-run preview) was carried out.
    `refused`: validation stopped it before any file changed.
    `failed`: rope raised or did not finish; files may have changed.
    """

    status: RopeStatus
    text: str


# Gitignore utilities copied from p_workspace (directory_utils.py).
# TODO: Refactor into shared mcp_utils package later.


def read_gitignore_rules(
    gitignore_path: Path,
) -> Callable[[str], bool] | None:
    """Read and parse a .gitignore file to create a matcher function.

    Args:
        gitignore_path: Path to the .gitignore file

    Returns:
        A matcher function, or None if file doesn't exist.
    """
    if not gitignore_path.is_file():
        logger.debug("No .gitignore file found at %s", gitignore_path)
        return None

    from igittigitt import (  # pylint: disable=import-error,import-outside-toplevel
        IgnoreParser,
    )

    try:
        logger.debug("Parsing gitignore file at %s", gitignore_path)
        parser = IgnoreParser()
        parser.parse_rule_file(gitignore_path)

        def matcher(path: str) -> bool:
            return bool(parser.match(path))

        return matcher

    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.warning("Error reading/parsing gitignore: %s", str(exc))
        return None


def _build_ignored_resources(project_dir: Path) -> list[str]:
    """Build rope ignored_resources from .gitignore + hardcoded defaults.

    Returns:
        Patterns to pass as rope's `ignored_resources`.
    """
    patterns = list(_DEFAULT_IGNORED)

    gitignore_path = project_dir / ".gitignore"
    matcher = read_gitignore_rules(gitignore_path)

    if matcher is not None:
        try:
            for root, dirs, _files in os.walk(project_dir):
                root_path = Path(root)
                surviving: list[str] = []
                for d in dirs:
                    if d in patterns:
                        continue  # already ignored by defaults
                    abs_dir = str(root_path / d)
                    if matcher(abs_dir):
                        try:
                            rel_path = str((root_path / d).relative_to(project_dir))
                        except ValueError:
                            continue
                        if rel_path not in patterns:
                            patterns.append(rel_path)
                    else:
                        surviving.append(d)
                dirs[:] = surviving  # only descend into non-ignored dirs
        except OSError as exc:
            logger.warning("Error scanning project dir for gitignore: %s", exc)

    # Rope compiles patterns as regex — backslashes cause invalid escapes on Windows.
    return [p.replace("\\", "/") for p in patterns]


@contextmanager
def _with_rope_project(project_dir: Path) -> Iterator[Project]:
    """Context manager: open fresh rope Project, yield, close.

    Yields:
        A configured `rope.base.project.Project` for `project_dir`.
    """
    from rope.base.project import (  # pylint: disable=import-error,import-outside-toplevel
        Project,
    )

    ignored = _build_ignored_resources(project_dir)
    project = Project(str(project_dir), ropefolder=None, ignored_resources=ignored)
    project.prefs["prefer_module_from_imports"] = True
    try:
        yield project
    finally:
        project.close()


def _get_top_level_symbols(source: str) -> list[str]:
    """Parse source and return top-level symbol names.

    Returns:
        Names of top-level functions, classes, and assigned variables.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []

    symbols: list[str] = []
    for node in ast.iter_child_nodes(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            symbols.append(node.name)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    symbols.append(target.id)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            symbols.append(node.target.id)
    return symbols


def _find_symbol_offset(source: str, symbol_name: str) -> int | None:
    """Find the byte offset of a top-level symbol in source code.

    Returns:
        Byte offset of `symbol_name`, or None if not found / parse error.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None

    for node in ast.iter_child_nodes(tree):
        name: str | None = None
        col: int = 0
        line: int = 0
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            name = node.name
            line = node.lineno
            # col_offset points to the keyword (def/class/async), not the name.
            # Advance past the keyword to point at the identifier.
            if isinstance(node, ast.AsyncFunctionDef):
                col = node.col_offset + len("async def ")
            elif isinstance(node, ast.FunctionDef):
                col = node.col_offset + len("def ")
            else:
                col = node.col_offset + len("class ")
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == symbol_name:
                    name = target.id
                    line = target.lineno
                    col = target.col_offset
                    break
        elif (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == symbol_name
        ):
            name = node.target.id
            line = node.target.lineno
            col = node.target.col_offset

        if name == symbol_name:
            # Convert line/col to offset
            lines = source.splitlines(keepends=True)
            offset = sum(len(lines[i]) for i in range(line - 1)) + col
            return offset

    return None


def _format_changes(
    changes: ChangeSet, dry_run: bool, pre_existing: set[str] | None = None
) -> str:
    """Format a rope ChangeSet into a human-readable report.

    Args:
        changes: The rope ChangeSet to format.
        dry_run: Whether this is a dry-run preview.
        pre_existing: Paths that existed before the operation. Used in
            non-dry-run mode to distinguish created vs modified files.

    Returns:
        Multi-line text listing each created/modified path.
    """
    prefix = "[DRY RUN] Would modify" if dry_run else "Modified"
    create_prefix = "[DRY RUN] Would create" if dry_run else "Created"
    lines: list[str] = []
    seen: set[str] = set()

    for change in changes.changes:
        rel_path = change.resource.path
        if rel_path in seen:
            continue
        seen.add(rel_path)
        if dry_run:
            # Before project.do(), exists() is accurate.
            if change.resource.exists():
                lines.append(f"  {prefix}: {rel_path}")
            else:
                lines.append(f"  {create_prefix}: {rel_path}")
        else:
            # After project.do(), everything exists; use pre_existing set.
            if pre_existing is not None and rel_path not in pre_existing:
                lines.append(f"  {create_prefix}: {rel_path}")
            else:
                lines.append(f"  {prefix}: {rel_path}")

    return "\n".join(lines)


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
    import rope.refactor.move  # pylint: disable=import-error,import-outside-toplevel

    abs_source = project_dir / source_file
    abs_dest = project_dir / dest_file

    # --- Upfront validation (all-or-nothing) ---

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
            return RopeOutcome("done", "\n".join(line for line in dry_lines if line))

        # Remove self-referencing imports from destination
        dest_module_dotted = dest_file.replace("/", ".").removesuffix(".py")
        removed_imports = _remove_self_imports(abs_dest, dest_module_dotted)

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
        result_lines.append(
            "Note: Review symbol order and imports in all affected files."
        )
        return RopeOutcome("done", "\n".join(line for line in result_lines if line))

    except Exception as exc:  # pylint: disable=broad-exception-caught
        msg = f"Error moving symbol: {exc}"
        if isinstance(exc, AttributeError):
            msg += (
                "\nHint: rope could not analyze the source module. "
                "Try moving the symbols individually, or move the file manually."
            )
        return RopeOutcome("failed", msg)


def _symbol_not_found(source_text: str, name: str, file_path: str) -> str:
    """Build the "symbol not found" message, listing the available symbols.

    Returns:
        The message text.
    """
    available = _get_top_level_symbols(source_text)
    available_str = ", ".join(available) if available else "(none)"
    return (
        f"Symbol '{name}' not found in {file_path}.\n"
        f"Only top-level symbols (functions, classes, variables) are supported.\n"
        f"Available top-level symbols: {available_str}"
    )


def _run_rope_subprocess(
    operation: str,
    args_dict: dict[str, object],
    timeout: int = 120,
) -> RopeOutcome:
    """Run a rope operation in an isolated subprocess.

    Why a subprocess rather than a thread:
    a timeout can kill a subprocess, while a thread cannot be killed, and
    rope's project state stays out of the server process.

    The subprocess runs with stdin=DEVNULL and file-based stdout, using the
    same execute_command pattern as the pytest/pylint/mypy runners in this
    project.

    Returns:
        The child's outcome; `failed` when the child timed out, could not
        start, exited non-zero, or printed no readable status.
    """
    command = [
        sys.executable,
        "-m",
        "mcp_tools_py.refactoring.rope_cli",
        operation,
        json.dumps(args_dict),
    ]
    result = execute_command(
        command=command,
        cwd=str(args_dict["project_dir"]),
        timeout_seconds=timeout,
    )

    if result.timed_out:
        return RopeOutcome("failed", f"Error: {operation} timed out after {timeout}s")

    if result.execution_error:
        return RopeOutcome(
            "failed", f"Error running {operation}: {result.execution_error}"
        )

    if result.return_code != 0:
        # rope_cli outputs structured JSON errors to stdout
        try:
            output = json.loads(result.stdout)
            if "error" in output:
                return RopeOutcome("failed", f"Error in {operation}: {output['error']}")
        except (json.JSONDecodeError, ValueError, TypeError):
            pass
        stderr = result.stderr.strip()
        return RopeOutcome(
            "failed",
            f"Error running {operation} (exit {result.return_code}): {stderr}",
        )

    # Log stderr warnings/logs for debugging (rope emits to stderr)
    if result.stderr and result.stderr.strip():
        stderr_preview = result.stderr.strip()[:200]
        logger.debug("rope subprocess stderr: %s", stderr_preview)

    # Parse JSON output from rope_cli
    try:
        output = json.loads(result.stdout)
        if "error" in output:
            return RopeOutcome("failed", f"Error in {operation}: {output['error']}")
        status = output["status"]
        if status in get_args(RopeStatus):
            return RopeOutcome(status, str(output["result"]))
    except (json.JSONDecodeError, KeyError, TypeError):
        pass
    # No readable status: report the raw stdout
    stdout = result.stdout.strip()
    return RopeOutcome("failed", stdout or "No output from rope")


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


def _collect_existing_paths(changes: ChangeSet) -> set[str]:
    """Return the set of resource paths that exist before project.do().

    Returns:
        Resource paths from `changes` that already exist on disk.
    """
    return {
        change.resource.path for change in changes.changes if change.resource.exists()
    }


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
    import rope.refactor.rename  # pylint: disable=import-error,import-outside-toplevel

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

    except Exception as exc:  # pylint: disable=broad-exception-caught
        return RopeOutcome("failed", f"Error renaming '{symbol_name}': {exc}")


def _raise_unless_done(outcome: RopeOutcome) -> str:
    """Return the text of a done outcome.

    Returns:
        `outcome.text`.

    Raises:
        ToolFailure: the outcome is `refused` or `failed`.
    """
    if outcome.status != "done":
        raise ToolFailure(outcome.text)
    return outcome.text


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
    import rope.refactor.move  # pylint: disable=import-error,import-outside-toplevel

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

    except Exception as exc:  # pylint: disable=broad-exception-caught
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
