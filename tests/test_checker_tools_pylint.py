"""Tests for the reply of the run_pylint_check MCP tool."""

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_tools_py.checker_tools import CheckerTools
from mcp_tools_py.utils.python_environment import PythonEnvironment
from mcp_tools_py.utils.tool_context import ToolContext
from mcp_tools_py.utils.tool_wrapper import ToolFailure

_PYLINT_NO_ISSUES = "Pylint check completed. No issues found that require attention."


def _capture_tool(
    tool_context: ToolContext,
    tool_name: str,
) -> Any:
    """Register checker tools and capture a specific tool function."""
    captured_fns: dict[str, Any] = {}

    def capture(fn: Any) -> Any:
        captured_fns[fn.__name__] = fn
        return fn

    mock_mcp = MagicMock()
    mock_mcp.tool.return_value = capture
    checker = CheckerTools(tool_context)
    checker.register(mock_mcp)
    return captured_fns[tool_name]


@pytest.mark.parametrize(
    ("prompt_result", "expected"),
    [
        (
            ("PROMPT", "workers: 3 (config.toml)"),
            "workers: 3 (config.toml)\n\nPROMPT",
        ),
        ((None, "NOTE"), f"NOTE\n\n{_PYLINT_NO_ISSUES}"),
        ((None, None), _PYLINT_NO_ISSUES),
    ],
    ids=["prompt-with-note", "no-issues-with-note", "no-note"],
)
def test_pylint_workers_note_prepended(
    tool_context: ToolContext,
    prompt_result: tuple[str | None, str | None],
    expected: str,
) -> None:
    """The workers note, when set, comes first, then a blank line and the reply."""
    run_pylint = _capture_tool(tool_context, "run_pylint_check")

    with (
        patch(
            "mcp_tools_py.checker_tools.pylint_tool.resolve_target_directories",
            return_value=["src"],
        ),
        patch(
            "mcp_tools_py.checker_tools.pylint_tool.get_pylint_prompt",
            return_value=prompt_result,
        ),
    ):
        result = run_pylint()

    assert result == expected


def test_pylint_unknown_option_is_failure(tmp_path: Path) -> None:
    """A real pylint run that cannot start is reported as a failure."""
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "mod.py").write_text('"""Module."""\n', encoding="utf-8")
    context = ToolContext(project_dir=tmp_path, environment=PythonEnvironment.resolve())
    run_pylint = _capture_tool(context, "run_pylint_check")

    with pytest.raises(ToolFailure) as exc_info:
        run_pylint(extra_args=["--no-such-option"])

    message = str(exc_info.value)
    assert "Pylint analysis failed" in message
    assert "no-such-option" in message
