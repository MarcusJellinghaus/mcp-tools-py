"""Shared fixtures for the refactoring tests."""

from collections.abc import Iterator
from pathlib import Path

import pytest

from mcp_tools_py.refactoring.jedi_tools import _get_project


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A package with one module defining three symbols and one consumer."""
    src = tmp_path / "src"
    src.mkdir()
    (src / "__init__.py").write_text("")
    (src / "foo.py").write_text(
        "def my_func():\n    return 42\n\n\nclass MyClass:\n    pass\n"
    )
    (src / "bar.py").write_text("from src.foo import my_func\n\nX = my_func()\n")
    return tmp_path


@pytest.fixture
def sample_project(tmp_path: Path) -> Path:
    """Create a minimal Python project with 2 modules."""
    src = tmp_path / "src"
    src.mkdir()
    (src / "__init__.py").write_text("")
    (src / "foo.py").write_text(
        "def my_func():\n"
        "    return 42\n"
        "\n"
        "\n"
        "class MyClass:\n"
        "    pass\n"
        "\n"
        "\n"
        'MY_VAR = "hello"\n'
    )
    (src / "bar.py").write_text(
        "from src.foo import my_func\n\n\ndef use_it():\n    return my_func()\n"
    )
    (tmp_path / "test_x.py").write_text(
        'TARGET = "src.foo.my_func"\nOTHER = "src.foo.my_func_other"\n'
    )
    return tmp_path


@pytest.fixture(autouse=True)
def _clear_project_cache() -> Iterator[None]:
    """Drop cached jedi projects so their child processes are released."""
    _get_project.cache_clear()
    yield
    _get_project.cache_clear()
