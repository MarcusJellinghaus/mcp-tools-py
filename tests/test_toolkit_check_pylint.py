"""Tests for how PythonToolkit's `check` action reports a pylint result."""

from pathlib import Path

import pytest
from mcp_coder_utils.toolkit import ActionRequest

from mcp_tools_py.code_checker_mypy.models import MypyResult
from mcp_tools_py.code_checker_pylint.models import PylintMessage, PylintResult
from mcp_tools_py.toolkit import PythonToolkit
from tests.test_toolkit_check import (
    _CLEAN_SRC,
    _FULL_CLEAN_SUFFIX,
    _patch_full_depth_clean,
    _write_check_project,
)

_WORKERS_NOTE = "workers: 4 (auto, Windows, CPU load 48 %)"

_PYLINT_MESSAGE = PylintMessage(
    type="warning",
    module="mod",
    obj="",
    line=3,
    column=0,
    path="src/mod.py",
    symbol="unused-import",
    message="Unused import os",
    message_id="W0611",
)


def _pylint_summary_part(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pylint_result: PylintResult
) -> str:
    """Run `check@full` with mypy and the other tools clean and pylint faked.

    Returns:
        The pylint part of the merged summary.
    """
    _write_check_project(tmp_path, _CLEAN_SRC)
    _patch_full_depth_clean(monkeypatch)
    monkeypatch.setattr(
        "mcp_tools_py.toolkit_checks.run_mypy_check",
        lambda *args, **kwargs: MypyResult(return_code=0, messages=[]),
    )
    monkeypatch.setattr(
        "mcp_tools_py.toolkit_checks.get_pylint_results",
        lambda *args, **kwargs: pylint_result,
    )
    request = ActionRequest(
        action="check", depth="full", project_dir=tmp_path, params={}
    )

    summary = PythonToolkit().run(request).summary

    mypy_part = "mypy found no issues.; "
    assert summary.startswith(mypy_part) and summary.endswith(_FULL_CLEAN_SUFFIX)
    return summary.removeprefix(mypy_part).removesuffix(_FULL_CLEAN_SUFFIX)


class TestRunCheckPylintWorkersNote:
    """The pylint run's workers note ends pylint's part of the summary."""

    def test_ok_summary_ends_with_note(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        part = _pylint_summary_part(
            tmp_path, monkeypatch, PylintResult(0, [], workers_note=_WORKERS_NOTE)
        )
        assert part == f"pylint found no issues. {_WORKERS_NOTE}"

    def test_findings_summary_ends_with_note(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        part = _pylint_summary_part(
            tmp_path,
            monkeypatch,
            PylintResult(4, [_PYLINT_MESSAGE], workers_note=_WORKERS_NOTE),
        )
        assert part == f"pylint found 1 issue(s). {_WORKERS_NOTE}"

    @pytest.mark.parametrize(
        ("result", "expected_error"),
        [
            (
                PylintResult(
                    1,
                    [],
                    error="timed out after 600 seconds",
                    workers_note=_WORKERS_NOTE,
                    timed_out=True,
                ),
                "pylint timed out after 600 s (check default 600 s)",
            ),
            (
                PylintResult(
                    1,
                    [],
                    error="Process failed with exit code 1 stderr: Traceback (most"
                    ' recent call last):\n  File "pylint", line 1\n'
                    "RuntimeError: worker crashed",
                    workers_note=_WORKERS_NOTE,
                ),
                "pylint: Process failed with exit code 1 stderr: Traceback (most"
                ' recent call last): File "pylint", line 1 RuntimeError: worker'
                " crashed",
            ),
        ],
        ids=["timeout", "execution-error-multiline-stderr"],
    )
    def test_error_summary_ends_with_note_after_semicolon(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        result: PylintResult,
        expected_error: str,
    ) -> None:
        part = _pylint_summary_part(tmp_path, monkeypatch, result)
        assert part == f"{expected_error}; {_WORKERS_NOTE}"
        assert "\n" not in part

    def test_no_note_leaves_summary_unchanged(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        part = _pylint_summary_part(tmp_path, monkeypatch, PylintResult(0, []))
        assert part == "pylint found no issues."
