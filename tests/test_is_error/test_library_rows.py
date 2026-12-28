"""isError rows of the library tools, through a real client session."""

from pathlib import Path
from typing import Any

import pytest

from tests.test_is_error._session import call_tool


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("name", "args", "expected"),
    [
        (
            "get_library_source",
            {"import_path": "json.JSONEncoder"},
            "class JSONEncoder",
        ),
        (
            "search_library_files",
            {"scope": "json", "glob": "*.py"},
            "__init__.py",
        ),
    ],
    ids=["source", "search"],
)
async def test_library_tool_delivered_is_not_an_error(
    tmp_path: Path, name: str, args: dict[str, Any], expected: str
) -> None:
    """Source or search results delivered is a normal reply."""
    is_error, text = await call_tool(tmp_path, name, args)
    assert not is_error, text
    assert expected in text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("name", "args", "expected"),
    [
        (
            "get_library_source",
            {"import_path": "json.NoSuchThing"},
            "'NoSuchThing' not found in module 'json'",
        ),
        (
            "get_library_source",
            {"import_path": "no_such_module_xyz"},
            "Module 'no_such_module_xyz' not found",
        ),
        (
            "search_library_files",
            {"scope": "no_such_module_xyz"},
            "no_such_module_xyz",
        ),
        (
            "search_library_files",
            {"scope": "json", "glob": "#comment"},
            "matches nothing by construction",
        ),
    ],
    ids=["missing-attribute", "missing-module", "unknown-scope", "comment-glob"],
)
async def test_library_tool_not_delivered_is_an_error(
    tmp_path: Path, name: str, args: dict[str, Any], expected: str
) -> None:
    """A lookup or search that cannot deliver is an MCP error."""
    is_error, text = await call_tool(tmp_path, name, args)
    assert is_error, text
    assert expected in text
