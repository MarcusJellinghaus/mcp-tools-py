"""Jedi-based symbol discovery and reference finding."""

from __future__ import annotations

import atexit
import shutil
import tempfile
from functools import cache
from pathlib import Path
from typing import Any

from mcp_tools_py.utils.tool_wrapper import ToolFailure


@cache
def _private_cache_directory() -> str:
    """Create a jedi cache directory that only this process writes to.

    `parso` saves a pickle by truncating the target file and then dumping
    into it, and its reader tolerates only a missing file. Processes that
    share jedi's default `~/.cache/jedi` — pytest-xdist workers, a second
    server, an editor — can therefore hand each other a half-written
    pickle, which surfaces as `EOFError: Ran out of input`. A per-process
    directory removes the shared file.

    Returns:
        Path to a temporary directory, removed when the process exits.
    """
    directory = tempfile.mkdtemp(prefix="mcp-tools-py-jedi-")
    atexit.register(shutil.rmtree, directory, ignore_errors=True)
    return directory


@cache
def _get_project(project_dir: str, interpreter: str) -> tuple[Any | None, str | None]:
    """Build a jedi project that resolves names in `interpreter`.

    The environment is forced here rather than left to `jedi.Script`, which
    is the first caller of `Project.get_environment()`: an unusable
    interpreter must fail inside this try, not later at the call site.
    `get_environment()` memoises on the project, so forcing it costs no
    extra child process.

    Failures are cached alongside successes — a fixed environment needs a
    server restart either way, and this avoids one spawn attempt per call.

    Args:
        project_dir: Absolute path to project root.
        interpreter: Path to the Python interpreter to resolve names in.

    Returns:
        `(project, None)`, or `(None, error_message)` when the environment
        cannot be used.
    """
    import jedi  # pylint: disable=import-error,import-outside-toplevel

    jedi.settings.cache_directory = _private_cache_directory()

    try:
        project = jedi.Project(path=project_dir, environment_path=interpreter)
        project.get_environment()
    except Exception as exc:  # pylint: disable=broad-exception-caught
        return None, (
            f"Error: cannot analyse against the Python environment at "
            f"'{interpreter}': {exc}"
        )
    return project, None


def list_symbols(project_dir: Path, file_path: str, interpreter: str) -> str:
    """List all top-level symbols in a file.

    Args:
        project_dir: Absolute path to project root.
        file_path: File path relative to project root.
        interpreter: Path to the Python interpreter to resolve names in.

    Returns:
        Formatted string listing symbols, or "No symbols found in <file>"
        for a module without top-level definitions.

    Raises:
        ToolFailure: the file does not exist, the Python environment
            cannot be used, or jedi failed to analyse the file.
    """
    import jedi  # pylint: disable=import-error,import-outside-toplevel

    abs_path = project_dir / file_path
    if not abs_path.exists():
        raise ToolFailure(f"Error: file not found: {file_path}")

    source = abs_path.read_text(encoding="utf-8")
    project, error = _get_project(str(project_dir), interpreter)
    if error is not None:
        raise ToolFailure(error)
    script = jedi.Script(code=source, path=str(abs_path), project=project)

    try:
        names = script.get_names(all_scopes=False, definitions=True)
    except Exception as exc:  # pylint: disable=broad-exception-caught
        raise ToolFailure(f"Error analyzing {file_path}: {exc}") from exc

    # Filter to top-level definitions only (exclude imports)
    top_level = _filter_top_level(names, exclude_imports=True)

    if not top_level:
        return f"No symbols found in {file_path}"

    lines = [f"Symbols in {file_path}:"]
    for name in top_level:
        symbol_type = name.type
        lines.append(f"  {symbol_type}: {name.name} (line {name.line})")

    return "\n".join(lines)


def _is_import(name: Any) -> bool:
    """Check if a jedi Name originates from an import statement.

    Returns:
        True if the name is part of an `import` or `from ... import`.
    """
    tree_name = getattr(getattr(name, "_name", None), "tree_name", None)
    if tree_name is None:
        return False
    node = tree_name.parent
    while node is not None:
        if node.type in ("import_name", "import_from"):
            return True
        node = node.parent
    return False


def _filter_top_level(names: list[Any], *, exclude_imports: bool = False) -> list[Any]:
    """Filter jedi names to top-level symbols only.

    Returns:
        Names whose parent scope is the module (optionally excluding imports).
    """
    result: list[Any] = []
    for name in names:
        parent = name.parent()
        if parent is not None and parent.type == "module":
            if exclude_imports and _is_import(name):
                continue
            result.append(name)
    return result


def find_references(
    project_dir: Path, file_path: str, symbol_name: str, interpreter: str
) -> str:
    """Find all references to a symbol across the project.

    Args:
        project_dir: Absolute path to project root.
        file_path: File path relative to project root.
        symbol_name: Name of the top-level symbol.
        interpreter: Path to the Python interpreter to resolve names in.

    Returns:
        Formatted string listing references, or "No references found for
        '<symbol>'" when jedi reports none.

    Raises:
        ToolFailure: the file does not exist, the Python environment
            cannot be used, the symbol is not a top-level name of the file,
            or jedi failed while finding references.
    """
    import jedi  # pylint: disable=import-error,import-outside-toplevel

    abs_path = project_dir / file_path
    if not abs_path.exists():
        raise ToolFailure(f"Error: file not found: {file_path}")

    source = abs_path.read_text(encoding="utf-8")
    project, error = _get_project(str(project_dir), interpreter)
    if error is not None:
        raise ToolFailure(error)

    # Find the symbol's position using get_names
    script = jedi.Script(code=source, path=str(abs_path), project=project)
    names = script.get_names(all_scopes=False, definitions=True)
    top_level = _filter_top_level(names)

    target = None
    for name in top_level:
        if name.name == symbol_name:
            target = name
            break

    if target is None:
        available = [n.name for n in top_level]
        available_str = ", ".join(available) if available else "(none)"
        raise ToolFailure(
            f"Symbol '{symbol_name}' not found in {file_path}.\n"
            f"Available top-level symbols: {available_str}"
        )

    line = target.line
    col = target.column

    # Reading a reference's details infers types, so the formatting loop
    # can fail the same ways the lookup can and belongs in the same try.
    try:
        refs = script.get_references(line=line, column=col)

        if not refs:
            return f"No references found for '{symbol_name}'"

        lines = [f"References to '{symbol_name}' ({len(refs)} found):"]
        for ref in refs:
            ref_path = ref.module_path
            if ref_path is not None:
                try:
                    rel = Path(ref_path).relative_to(project_dir)
                except ValueError:
                    rel = Path(ref_path)
            else:
                rel = Path(file_path)
            description = ref.description
            lines.append(f"  {rel}:{ref.line}: {description}")
    except Exception as exc:  # pylint: disable=broad-exception-caught
        raise ToolFailure(
            f"Error finding references for '{symbol_name}': {exc}"
        ) from exc

    return "\n".join(lines)
