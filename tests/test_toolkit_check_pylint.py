"""Tests for how PythonToolkit's `check` action reports a pylint result."""

from pathlib import Path

import pytest
from mcp_coder_utils.toolkit import ActionRequest

from mcp_tools_py.code_checker_mypy.models import MypyResult
from mcp_tools_py.code_checker_pylint.models import PylintMessage, PylintResult
from mcp_tools_py.toolkit import PythonToolkit

_CLEAN_SRC = '''"""Module docstring."""


def add(a: int, b: int) -> int:
    """Add two numbers."""
    return a + b
'''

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


def _write_check_project(project_dir: Path, source: str) -> None:
    src_dir = project_dir / "src"
    src_dir.mkdir()
    (src_dir / "mod.py").write_text(source)


def _pylint_summary_part(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pylint_result: PylintResult
) -> str:
    """Run `check@standard` with mypy clean and pylint faked.

    Returns:
        The pylint part of the merged summary.
    """
    _write_check_project(tmp_path, _CLEAN_SRC)
    monkeypatch.setattr(
        "mcp_tools_py.toolkit_checks.run_mypy_check",
        lambda *args, **kwargs: MypyResult(return_code=0, messages=[]),
    )
    monkeypatch.setattr(
        "mcp_tools_py.toolkit_checks.get_pylint_results",
        lambda *args, **kwargs: pylint_result,
    )
    request = ActionRequest(
        action="check", depth="standard", project_dir=tmp_path, params={}
    )

    result = PythonToolkit().run(request)

    parts = [p for p in result.summary.split("; ") if p.startswith("pylint")]
    assert len(parts) == 1
    return parts[0]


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

    def test_error_summary_ends_with_note(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        part = _pylint_summary_part(
            tmp_path,
            monkeypatch,
            PylintResult(1, [], error="pylint timed out", workers_note=_WORKERS_NOTE),
        )
        assert part == f"pylint timed out {_WORKERS_NOTE}"

    def test_no_note_leaves_summary_unchanged(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        part = _pylint_summary_part(tmp_path, monkeypatch, PylintResult(0, []))
        assert part == "pylint found no issues."
