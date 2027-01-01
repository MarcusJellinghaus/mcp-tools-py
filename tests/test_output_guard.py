"""Every registered tool's string output passes through the global guard."""

import inspect
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from mcp.server.fastmcp.exceptions import ToolError

from mcp_tools_py.server import ToolServer
from mcp_tools_py.utils.mcp_protocols import (
    GUARD_ATTR,
    LOCK_KEY_ATTR,
    TOOL_LOCK_KEYS,
    GuardedMCP,
    _append_paragraph,
    _busy_message,
)
from mcp_tools_py.utils.report_budget import GUARD_HINT, GUARD_LINES
from mcp_tools_py.utils.tool_wrapper import ToolFailure
from tests._tool_capture import sync_tool

EXPECTED_TOOL_COUNT = 19
UNLOCKED_TOOLS = {"get_library_source", "search_library_files", "sleep"}
PROJECT_WRITES = {
    "run_format_code",
    "run_ruff_fix",
    "move_symbol",
    "move_module",
    "rename_symbol",
}
JEDI = {"list_symbols", "find_references"}


def _tools(server: ToolServer) -> list[Any]:
    return list(server.mcp._tool_manager.list_tools())  # type: ignore[attr-defined]


def test_every_registered_tool_is_guarded(tmp_path: Path) -> None:
    """All 19 tools are guarded async wrappers with the expected lock keys."""
    tools = _tools(ToolServer(tmp_path))
    assert len(tools) == EXPECTED_TOOL_COUNT
    names = {tool.name for tool in tools}
    assert set(TOOL_LOCK_KEYS) <= names

    keys: dict[str, str | None] = {}
    for tool in tools:
        assert getattr(tool.fn, GUARD_ATTR, False), tool.name
        assert inspect.iscoroutinefunction(tool.fn), tool.name
        assert hasattr(tool.fn, LOCK_KEY_ATTR), tool.name
        keys[tool.name] = getattr(tool.fn, LOCK_KEY_ATTR)

    assert {name for name, key in keys.items() if key is None} == UNLOCKED_TOOLS
    assert {name for name, key in keys.items() if key == "project-writes"} == (
        PROJECT_WRITES
    )
    assert {name for name, key in keys.items() if key == "jedi"} == JEDI
    for tool in tools:
        if keys[tool.name] is None:
            continue
        assert isinstance(keys[tool.name], str), tool.name
        signature = inspect.signature(tool.fn, eval_str=True)
        assert signature.return_annotation is str, tool.name


def test_guarded_tool_keeps_its_parameter_schema(tmp_path: Path) -> None:
    """The wrapper keeps the wrapped signature, so the schema lists parameters."""
    tools = {tool.name: tool for tool in _tools(ToolServer(tmp_path))}
    assert "max_issues" in tools["run_mypy_check"].parameters["properties"]


class _FakeMCP:
    def __init__(self) -> None:
        self.registered: list[Callable[..., Any]] = []

    def tool(self) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
            self.registered.append(func)
            return func

        return decorator

    def run(self) -> None:
        """Do nothing."""


def test_guard_bounds_string_results_and_passes_dicts() -> None:
    """A 2000-line string is bounded with the hint; a dict is untouched."""
    fake = _FakeMCP()
    guarded = GuardedMCP(fake, error_class=ToolError)

    @guarded.tool()
    def big() -> str:
        return "\n".join(f"line {i}" for i in range(2000))

    @guarded.tool()
    def data() -> dict[str, int]:
        return {"a": 1}

    result = sync_tool(fake.registered[0])()
    assert len(result.splitlines()) <= GUARD_LINES
    assert result.endswith(GUARD_HINT)
    assert sync_tool(fake.registered[1])() == {"a": 1}
    assert big.__name__ == "big"
    assert sync_tool(data)() == {"a": 1}


def test_registered_function_is_the_error_converting_wrapper() -> None:
    """The registered function carries the guard attributes and raises error_class."""
    fake = _FakeMCP()
    guarded = GuardedMCP(fake, error_class=ToolError)

    @guarded.tool()
    def failing() -> str:
        """Fail."""
        raise ToolFailure("could not run")

    registered = fake.registered[0]
    assert getattr(registered, GUARD_ATTR) is True
    assert getattr(registered, LOCK_KEY_ATTR) == "failing"
    assert inspect.iscoroutinefunction(registered)
    assert "fails with a busy error instead" in (registered.__doc__ or "")
    with pytest.raises(ToolError, match="could not run"):
        sync_tool(registered)()


@pytest.mark.parametrize(
    ("elapsed", "started"),
    [(42.9, "42 s"), (59.9, "59 s"), (60.0, "1 min"), (200.0, "3 min")],
)
def test_busy_message_names_tool_and_floors_elapsed(
    elapsed: float, started: str
) -> None:
    """Elapsed time is floored to seconds below 60 s, to minutes from 60 s."""
    assert _busy_message("run_pytest_check", elapsed) == (
        f"run_pytest_check is already running in this server "
        f"(started {started} ago); retry when it finishes."
    )


def test_busy_message_without_holder_is_generic() -> None:
    """An empty holder snapshot gives a line without a tool name."""
    message = _busy_message(None, 0.0)
    assert message == (
        "A call sharing this tool's lock is already running in this server; "
        "retry when it finishes."
    )


def test_locked_tools_describe_their_wait_limit(tmp_path: Path) -> None:
    """Locked tools state the wait limit in their description; unlocked ones don't."""
    tools = _tools(ToolServer(tmp_path))
    for tool in tools:
        locked = getattr(tool.fn, LOCK_KEY_ATTR) is not None
        assert ("run one at a time in this server" in tool.description) is locked, (
            tool.name
        )
        assert ("more than 10 s" in tool.description) is locked, tool.name
        assert ("fails with a busy error instead" in tool.description) is locked, (
            tool.name
        )


def test_lock_line_names_every_tool_sharing_the_key(tmp_path: Path) -> None:
    """Shared keys list all members; the line is the description's last paragraph."""
    tools = {tool.name: tool for tool in _tools(ToolServer(tmp_path))}
    members = ", ".join(sorted(PROJECT_WRITES))
    ruff_fix = tools["run_ruff_fix"].description
    assert f"Calls of {members} run one at a time in this server" in ruff_fix
    assert ruff_fix.rstrip().splitlines()[-1].strip().startswith("Calls of ")
    assert (
        "Calls of find_references, list_symbols run one at a time"
        in tools["list_symbols"].description
    )
    assert (
        "Calls of run_pytest_check run one at a time"
        in tools["run_pytest_check"].description
    )


def test_append_paragraph_keeps_docstring_indentation() -> None:
    """The line becomes its own paragraph in the docstring's body indentation."""
    doc = "Summary.\n\n        Returns:\n            x.\n        "
    assert _append_paragraph(doc, "LINE") == (
        "Summary.\n\n        Returns:\n            x.\n\n        LINE\n        "
    )


def test_append_paragraph_without_doc_returns_line() -> None:
    """A missing docstring becomes just the line."""
    assert _append_paragraph(None, "LINE") == "LINE"


def test_append_paragraph_to_one_line_doc() -> None:
    """A one-line docstring has no indentation to copy."""
    assert _append_paragraph("Summary.", "LINE") == "Summary.\n\nLINE\n"
