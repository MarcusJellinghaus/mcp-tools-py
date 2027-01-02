"""Shared helpers of the three rope operation modules.

The public functions in rename_symbol.py, move_symbol.py and
move_module.py run rope in an isolated subprocess via rope_cli.py, so a
timeout can kill it and rope's project state stays out of the server
process.  Their _*_impl helpers contain the actual rope logic and are
called directly only from the CLI entry point or tests.
"""

from __future__ import annotations

import ast
import json
import logging
import os
import sys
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

    from igittigitt import (
        IgnoreParser,
    )

    try:
        logger.debug("Parsing gitignore file at %s", gitignore_path)
        parser = IgnoreParser()
        parser.parse_rule_file(gitignore_path)

        def matcher(path: str) -> bool:
            return bool(parser.match(path))

        return matcher

    except Exception as exc:  # noqa: BLE001  # third-party code; runs without a matcher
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
    from rope.base.project import (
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


def _collect_existing_paths(changes: ChangeSet) -> set[str]:
    """Return the set of resource paths that exist before project.do().

    Returns:
        Resource paths from `changes` that already exist on disk.
    """
    return {
        change.resource.path for change in changes.changes if change.resource.exists()
    }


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
