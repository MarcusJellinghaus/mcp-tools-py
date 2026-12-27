"""Tests for get_pylint_results() when pylint could not run."""

import json
import sys
from typing import Any
from unittest.mock import patch

import pytest

from mcp_tools_py.code_checker_pylint.runners import get_pylint_results
from mcp_tools_py.utils.subprocess_runner import MAX_STDERR_IN_ERROR
from tests.conftest import make_command_result

_RUNNERS = "mcp_tools_py.code_checker_pylint.runners"
_HINT = "extra_args probably redirected"


def _entry(message_id: str, symbol: str) -> dict[str, Any]:
    """One pylint JSON message entry."""
    return {
        "type": "warning",
        "module": "mod",
        "obj": "",
        "line": 1,
        "column": 0,
        "path": "src/mod.py",
        "symbol": symbol,
        "message": "text",
        "message-id": message_id,
    }


_W0611 = json.dumps([_entry("W0611", "unused-import")])
_F0001 = json.dumps([_entry("F0001", "fatal")])
_LONG_TRACEBACK = (
    "Traceback (most recent call last):\n"
    + "x" * (2 * MAX_STDERR_IN_ERROR)
    + "\nRuntimeError: boom"
)
_LONG_LINE = "a" * (2 * MAX_STDERR_IN_ERROR) + "END_OF_LINE"


def _run(return_code: int, stdout: str, stderr: str) -> Any:
    with patch(
        f"{_RUNNERS}.execute_command",
        return_value=make_command_result(
            return_code=return_code, stdout=stdout, stderr=stderr
        ),
    ):
        return get_pylint_results(
            project_dir=".",
            python_executable=sys.executable,
            target_directories=["src"],
        )


@pytest.mark.parametrize(
    ("return_code", "stdout", "stderr", "contains", "not_contains", "ends_with"),
    [
        (
            32,
            "",
            "usage: ... no such option: --no-such-option",
            [
                "pylint could not run (exit 32):",
                "usage: ... no such option: --no-such-option",
            ],
            [],
            None,
        ),
        (
            32,
            "[]",
            "bad option",
            ["pylint could not run (exit 32):", "bad option"],
            [],
            None,
        ),
        (0, "", "", ["exit 0", _HINT], [], None),
        (4, "", "", ["exit 4", _HINT], [], None),
        (32, "No files to lint", "", ["No files to lint"], [], None),
        (1, "", _LONG_TRACEBACK, [": ..."], ["Traceback"], "RuntimeError: boom"),
        (1, "", _LONG_LINE, ["..."], [], "END_OF_LINE"),
    ],
    ids=[
        "usage-error",
        "bit-32-wins-over-json",
        "empty-exit-0",
        "empty-exit-4",
        "stdout-detail",
        "long-traceback-keeps-end",
        "long-single-line-keeps-end",
    ],
)
def test_could_not_run_is_error(
    return_code: int,
    stdout: str,
    stderr: str,
    contains: list[str],
    not_contains: list[str],
    ends_with: str | None,
) -> None:
    result = _run(return_code, stdout, stderr)

    assert result.error is not None
    assert result.messages == []
    assert result.return_code == return_code
    for text in contains:
        assert text in result.error
    for text in not_contains:
        assert text not in result.error
    if ends_with is not None:
        assert result.error.endswith(ends_with)


@pytest.mark.parametrize(
    ("return_code", "stdout", "stderr", "message_ids"),
    [
        (1, "[]", "", []),
        (4, _W0611, "", ["W0611"]),
        (1, _F0001, "", ["F0001"]),
        (4, _W0611, "No module named pylint_django", ["W0611"]),
    ],
    ids=["fail-under-clean", "finding", "fatal-message", "json-with-module-stderr"],
)
def test_json_result_is_not_error(
    return_code: int, stdout: str, stderr: str, message_ids: list[str]
) -> None:
    result = _run(return_code, stdout, stderr)

    assert result.error is None
    assert [m.message_id for m in result.messages] == message_ids


def test_missing_pylint_detected_without_execution_error() -> None:
    result = _run(1, "", "No module named pylint")

    assert result.error is not None
    assert "pylint is not installed" in result.error


def test_error_keeps_workers_note() -> None:
    with patch(f"{_RUNNERS}.resolve_pylint_jobs", return_value=(None, "workers: NOTE")):
        result = _run(32, "", "bad option")

    assert result.error is not None
    assert result.workers_note == "workers: NOTE"
