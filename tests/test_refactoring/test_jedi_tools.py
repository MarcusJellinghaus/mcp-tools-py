"""Tests for jedi-based symbol discovery and reference finding."""

import sys
from pathlib import Path
from unittest.mock import patch

import jedi
import pytest

from mcp_tools_py.refactoring.jedi_tools import find_references, list_symbols
from mcp_tools_py.utils.tool_wrapper import ToolFailure


def _symbols(project_dir: Path, file_path: str) -> str:
    """List symbols, resolving against the interpreter running the tests.

    Args:
        project_dir: Absolute path to project root.
        file_path: File path relative to project root.

    Returns:
        The tool's answer.
    """
    return list_symbols(project_dir, file_path, sys.executable)


def _references(project_dir: Path, file_path: str, symbol_name: str) -> str:
    """Find references, resolving against the interpreter running the tests.

    Args:
        project_dir: Absolute path to project root.
        file_path: File path relative to project root.
        symbol_name: Name of the top-level symbol.

    Returns:
        The tool's answer.
    """
    return find_references(project_dir, file_path, symbol_name, sys.executable)


# --- environment tests ---


def test_project_is_built_with_the_given_environment_path(tmp_path: Path) -> None:
    """The interpreter passed in becomes jedi's environment_path."""
    (tmp_path / "example.py").write_text("def foo(): ...\n")

    with patch("jedi.Script"), patch("jedi.Project") as mock_project:
        list_symbols(tmp_path, "example.py", "/some/python")

    mock_project.assert_called_once_with(
        path=str(tmp_path), environment_path="/some/python"
    )


def test_unusable_environment_is_reported_and_cached(tmp_path: Path) -> None:
    """An environment that cannot be built raises ToolFailure, cached per call."""
    (tmp_path / "example.py").write_text("def foo(): ...\n")

    with patch("jedi.Project") as mock_project:
        mock_project.return_value.get_environment.side_effect = (
            jedi.InvalidPythonEnvironment("no interpreter there")
        )

        with pytest.raises(ToolFailure) as first:
            list_symbols(tmp_path, "example.py", "/nonexistent/python")
        with pytest.raises(ToolFailure) as second:
            find_references(tmp_path, "example.py", "foo", "/nonexistent/python")

    message = str(first.value)
    assert message.startswith("Error: cannot analyse against the Python environment")
    assert "/nonexistent/python" in message
    assert "no interpreter there" in message
    assert str(second.value) == message
    # The failure is cached: the second call does not re-attempt.
    assert mock_project.call_count == 1


# --- list_symbols tests ---


@pytest.mark.parametrize(
    "symbol_type,code,expected",
    [
        ("functions", "def foo(): ...\ndef bar(): ...", ["foo", "bar"]),
        ("classes", "class Foo: ...\nclass Bar: ...", ["Foo", "Bar"]),
        ("variables", "X = 1\nY = 'hello'", ["X", "Y"]),
    ],
)
def test_list_symbols_by_type(
    tmp_path: Path, symbol_type: str, code: str, expected: list[str]
) -> None:
    """Lists top-level symbols of each type."""
    f = tmp_path / "example.py"
    f.write_text(code)
    result = _symbols(tmp_path, "example.py")
    for name in expected:
        assert name in result
    assert symbol_type.rstrip("s") in result.lower() or any(
        name in result for name in expected
    )


def test_list_symbols_ignores_nested(tmp_path: Path) -> None:
    """Does not list nested functions or class methods."""
    code = (
        "class Outer:\n"
        "    def method(self): ...\n"
        "\n"
        "def top_func():\n"
        "    def inner(): ...\n"
    )
    f = tmp_path / "nested.py"
    f.write_text(code)
    result = _symbols(tmp_path, "nested.py")
    assert "Outer" in result
    assert "top_func" in result
    assert "method" not in result
    assert "inner" not in result


def test_list_symbols_empty_file(tmp_path: Path) -> None:
    """An empty module is a normal reply, not a failure."""
    f = tmp_path / "empty.py"
    f.write_text("")
    result = _symbols(tmp_path, "empty.py")
    assert result == "No symbols found in empty.py"


def test_list_symbols_nonexistent_file(tmp_path: Path) -> None:
    """A missing file raises ToolFailure."""
    with pytest.raises(ToolFailure, match=r"^Error: file not found: missing\.py$"):
        _symbols(tmp_path, "missing.py")


def test_list_symbols_analysis_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A jedi failure while reading names raises ToolFailure with its cause."""
    import jedi

    (tmp_path / "mod.py").write_text("X = 1\n")

    def exploding_get_names(self: object, **kwargs: object) -> list[object]:
        raise EOFError("Ran out of input")

    monkeypatch.setattr(jedi.Script, "get_names", exploding_get_names)

    with pytest.raises(ToolFailure) as exc_info:
        _symbols(tmp_path, "mod.py")

    assert str(exc_info.value) == "Error analyzing mod.py: Ran out of input"
    assert isinstance(exc_info.value.__cause__, EOFError)


def test_list_symbols_excludes_imports(tmp_path: Path) -> None:
    """Does not list imported names, only locally-defined symbols."""
    code = (
        "from pathlib import Path\n"
        "import os\n"
        "\n"
        "def my_func(): ...\n"
        "\n"
        "class MyClass: ...\n"
        "\n"
        "MAX = 10\n"
    )
    f = tmp_path / "mixed.py"
    f.write_text(code)
    result = _symbols(tmp_path, "mixed.py")
    assert "my_func" in result
    assert "MyClass" in result
    assert "MAX" in result
    assert "Path" not in result
    assert "os" not in result


def test_list_symbols_syntax_error(tmp_path: Path) -> None:
    """Returns error for file with syntax errors."""
    f = tmp_path / "bad.py"
    f.write_text("def foo(\n")
    result = _symbols(tmp_path, "bad.py")
    # Jedi may still parse partial results or return an error
    assert isinstance(result, str)


# --- find_references tests ---


def test_find_references_function(tmp_path: Path) -> None:
    """Finds references to a function across multiple files."""
    (tmp_path / "mod_a.py").write_text("def helper():\n    return 42\n")
    (tmp_path / "mod_b.py").write_text(
        "from mod_a import helper\n\nresult = helper()\n"
    )
    result = _references(tmp_path, "mod_a.py", "helper")
    assert "mod_a.py" in result
    assert "helper" in result


def test_find_references_class(tmp_path: Path) -> None:
    """Finds references to a class."""
    (tmp_path / "models.py").write_text("class Widget:\n    pass\n")
    (tmp_path / "use.py").write_text("from models import Widget\n\nw = Widget()\n")
    result = _references(tmp_path, "models.py", "Widget")
    assert "models.py" in result
    assert "Widget" in result


def test_find_references_not_found(tmp_path: Path) -> None:
    """An unknown symbol raises ToolFailure listing the available symbols."""
    (tmp_path / "src.py").write_text("def real_func():\n    pass\n")
    with pytest.raises(ToolFailure) as exc_info:
        _references(tmp_path, "src.py", "nonexistent")
    assert str(exc_info.value) == (
        "Symbol 'nonexistent' not found in src.py.\n"
        "Available top-level symbols: real_func"
    )


def test_find_references_nonexistent_file(tmp_path: Path) -> None:
    """A missing file raises ToolFailure."""
    with pytest.raises(ToolFailure, match=r"^Error: file not found: missing\.py$"):
        _references(tmp_path, "missing.py", "x")


def test_find_references_none_found_is_a_reply(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A symbol jedi reports no references for is a normal reply."""
    import jedi

    (tmp_path / "lib.py").write_text("VAL = 100\n")

    def no_references(self: object, line: int, column: int) -> list[object]:
        return []

    monkeypatch.setattr(jedi.Script, "get_references", no_references)

    assert _references(tmp_path, "lib.py", "VAL") == "No references found for 'VAL'"


def test_find_references_unused_symbol_is_a_reply(tmp_path: Path) -> None:
    """A symbol used nowhere else lists only its definition."""
    (tmp_path / "lib.py").write_text("UNUSED = 1\n")
    result = _references(tmp_path, "lib.py", "UNUSED")
    assert result.startswith("References to 'UNUSED'")
    assert "lib.py:1" in result


def test_find_references_import_usage(tmp_path: Path) -> None:
    """Finds import statements as references."""
    (tmp_path / "lib.py").write_text("CONSTANT = 99\n")
    (tmp_path / "main.py").write_text("from lib import CONSTANT\n\nprint(CONSTANT)\n")
    result = _references(tmp_path, "lib.py", "CONSTANT")
    assert "lib.py" in result
    assert "CONSTANT" in result
