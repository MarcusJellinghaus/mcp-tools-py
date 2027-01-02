"""Tests for RefactoringTools registration and relative-path output."""

import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from mcp_tools_py.refactoring import RefactoringTools
from mcp_tools_py.utils.python_environment import PythonEnvironment
from mcp_tools_py.utils.tool_context import ToolContext


def test_refactoring_tools_init_stores_timeout(tmp_path: Path) -> None:
    """RefactoringTools(context, timeout=60)._timeout == 60."""
    import sys

    from mcp_tools_py.refactoring import RefactoringTools
    from mcp_tools_py.utils.python_environment import PythonEnvironment
    from mcp_tools_py.utils.tool_context import ToolContext

    context = ToolContext(
        project_dir=tmp_path,
        environment=PythonEnvironment(Path(sys.executable)),
    )
    tools = RefactoringTools(context, timeout=60)
    assert tools._timeout == 60


def _context(project_dir: Path) -> ToolContext:
    """Build a context over `project_dir` and the running interpreter.

    Returns:
        A ToolContext whose environment is the interpreter running the tests.
    """
    return ToolContext(
        project_dir=project_dir,
        environment=PythonEnvironment(Path(sys.executable)),
    )


@pytest.fixture
def mock_mcp() -> MagicMock:
    """Create a mock FastMCP that captures tool registrations."""
    mcp = MagicMock()
    registered_functions: list[object] = []

    def tool_decorator() -> object:
        def decorator(fn: object) -> object:
            registered_functions.append(fn)
            return fn

        return decorator

    mcp.tool.side_effect = tool_decorator
    mcp._registered_functions = registered_functions
    return mcp


# --- Registration tests ---


def test_refactoring_tools_registers_five_tools(
    tmp_path: Path, mock_mcp: MagicMock
) -> None:
    """RefactoringTools registers all 5 tools on an MCP server."""
    tools = RefactoringTools(_context(tmp_path))
    tools.register(mock_mcp)

    assert mock_mcp.tool.call_count == 5


def test_refactoring_tools_registers_expected_names(
    tmp_path: Path, mock_mcp: MagicMock
) -> None:
    """RefactoringTools registers tools with the correct function names."""
    tools = RefactoringTools(_context(tmp_path))
    tools.register(mock_mcp)

    registered = mock_mcp._registered_functions
    names = {fn.__name__ for fn in registered}
    expected = {
        "list_symbols",
        "find_references",
        "move_symbol",
        "rename_symbol",
        "move_module",
    }
    assert names == expected


def test_move_symbol_timeout_seconds_is_plumbed(
    tmp_path: Path, mock_mcp: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """move_symbol passes timeout_seconds to rope, else the server default."""
    recorded: list[object] = []

    def fake_move_symbol(*args: object, timeout: object = None) -> str:
        recorded.append(timeout)
        return "ok"

    monkeypatch.setattr("mcp_tools_py.refactoring.rope_move_symbol", fake_move_symbol)

    tools = RefactoringTools(_context(tmp_path), timeout=60)
    tools.register(mock_mcp)
    move_symbol_fn = next(
        fn for fn in mock_mcp._registered_functions if fn.__name__ == "move_symbol"
    )

    move_symbol_fn(
        source_file="a.py", symbol_names=["X"], dest_file="b.py", timeout_seconds=7
    )
    move_symbol_fn(source_file="a.py", symbol_names=["X"], dest_file="b.py")

    assert recorded == [7, 60]


# --- Relative-path tests ---


def test_list_symbols_output_uses_relative_paths(tmp_path: Path) -> None:
    """list_symbols output contains relative paths, never absolute."""
    src = tmp_path / "example.py"
    src.write_text("def greet():\n    pass\n\nclass User:\n    pass\n")

    from mcp_tools_py.refactoring.jedi_tools import list_symbols

    result = list_symbols(tmp_path, "example.py", sys.executable)

    assert str(tmp_path) not in result
    assert "example.py" in result
    assert "greet" in result
    assert "User" in result


def test_find_references_output_uses_relative_paths(tmp_path: Path) -> None:
    """find_references output contains relative paths, never absolute."""
    (tmp_path / "models.py").write_text("class Item:\n    pass\n")
    (tmp_path / "use.py").write_text("from models import Item\n\nx = Item()\n")

    from mcp_tools_py.refactoring.jedi_tools import find_references

    result = find_references(tmp_path, "models.py", "Item", sys.executable)

    assert str(tmp_path) not in result
    assert "models.py" in result
    assert "Item" in result


def test_registered_list_symbols_uses_relative_paths(
    tmp_path: Path, mock_mcp: MagicMock
) -> None:
    """list_symbols via registration produces relative paths."""
    src = tmp_path / "mod.py"
    src.write_text("X = 42\n")

    tools = RefactoringTools(_context(tmp_path))
    tools.register(mock_mcp)

    # Find the registered list_symbols function
    registered = mock_mcp._registered_functions
    list_symbols_fn = next(fn for fn in registered if fn.__name__ == "list_symbols")

    result = list_symbols_fn(file="mod.py")

    assert str(tmp_path) not in result
    assert "mod.py" in result


def test_registered_find_references_uses_relative_paths(
    tmp_path: Path, mock_mcp: MagicMock
) -> None:
    """find_references via registration produces relative paths."""
    (tmp_path / "lib.py").write_text("VAL = 100\n")
    (tmp_path / "main.py").write_text("from lib import VAL\nprint(VAL)\n")

    tools = RefactoringTools(_context(tmp_path))
    tools.register(mock_mcp)

    registered = mock_mcp._registered_functions
    find_refs_fn = next(fn for fn in registered if fn.__name__ == "find_references")

    result = find_refs_fn(file="lib.py", symbol_name="VAL")

    assert str(tmp_path) not in result
    assert "lib.py" in result


# --- Cache isolation and error handling ---


def test_jedi_uses_a_private_cache_directory(tmp_path: Path) -> None:
    """jedi caches parse trees per process, not in the shared ~/.cache/jedi."""
    import jedi

    from mcp_tools_py.refactoring.jedi_tools import (
        _private_cache_directory,
        list_symbols,
    )

    (tmp_path / "mod.py").write_text("X = 42\n")

    list_symbols(tmp_path, "mod.py", sys.executable)

    cache_dir = Path(jedi.settings.cache_directory)
    assert cache_dir == Path(_private_cache_directory())
    assert cache_dir.name.startswith("mcp-tools-py-jedi-")
    assert cache_dir.is_dir()


def test_find_references_reports_failures_while_formatting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failure while reading a reference's details raises ToolFailure."""
    import jedi

    from mcp_tools_py.refactoring.jedi_tools import find_references
    from mcp_tools_py.utils.tool_wrapper import ToolFailure

    (tmp_path / "lib.py").write_text("VAL = 100\n")

    class _ExplodingRef:
        module_path = None
        line = 1

        @property
        def description(self) -> str:
            raise EOFError("Ran out of input")

    def fake_get_references(self: object, line: int, column: int) -> list[object]:
        return [_ExplodingRef()]

    monkeypatch.setattr(jedi.Script, "get_references", fake_get_references)

    with pytest.raises(ToolFailure) as exc_info:
        find_references(tmp_path, "lib.py", "VAL", sys.executable)

    message = str(exc_info.value)
    assert message.startswith("Error finding references for 'VAL':")
    assert "Ran out of input" in message
    assert isinstance(exc_info.value.__cause__, EOFError)


def test_registered_jedi_tools_raise_tool_failure(
    tmp_path: Path, mock_mcp: MagicMock
) -> None:
    """The registered jedi tools let ToolFailure through to the wrapper."""
    from mcp_tools_py.utils.tool_wrapper import ToolFailure

    (tmp_path / "lib.py").write_text("VAL = 100\n")
    tools = RefactoringTools(_context(tmp_path))
    tools.register(mock_mcp)
    registered = {fn.__name__: fn for fn in mock_mcp._registered_functions}

    with pytest.raises(ToolFailure, match="file not found: missing.py"):
        registered["list_symbols"](file="missing.py")
    with pytest.raises(ToolFailure, match="Symbol 'nope' not found in lib.py"):
        registered["find_references"](file="lib.py", symbol_name="nope")
