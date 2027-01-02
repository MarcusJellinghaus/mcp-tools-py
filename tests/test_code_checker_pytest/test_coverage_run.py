"""Tests for the coverage session of one pytest run."""

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_tools_py.code_checker_pytest.coverage_run import (
    CoverageTarget,
    Selection,
    coverage_session,
)
from tests.test_code_checker_pytest._coverage_report import _verdict

_MODULE = "mcp_tools_py.code_checker_pytest.coverage_run"
_SELECTION = Selection(line="selection: x", identity="identity")


@pytest.fixture(autouse=True)
def fail_under() -> Iterator[MagicMock]:
    """Keep the session from starting the interpreter."""
    with patch(f"{_MODULE}.read_fail_under", return_value=42.0) as mock_read:
        yield mock_read


def _target(project: Path) -> CoverageTarget:
    """A target measuring one source directory."""
    return CoverageTarget(
        project_dir=str(project),
        interpreter="python",
        test_folder="tests",
        coverage_source=None,
        sources=["src"],
        env_vars={"A": "1"},
        timeout_seconds=30,
    )


def test_yields_the_coverage_additions(tmp_path: Path) -> None:
    """args and env hold only what coverage adds; the run records the call."""
    with coverage_session(_target(tmp_path), _SELECTION, combine=True) as session:
        temp_dir = session.run.temp_dir
        assert os.path.isdir(temp_dir)
        assert "--cov=src" in session.args
        assert "--cov-fail-under=0" in session.args
        assert session.env == {"COVERAGE_FILE": os.path.join(temp_dir, ".coverage")}
        assert session.run.fail_under == 42.0
        assert session.run.selection == "selection: x"
        assert session.run.identity == "identity"
        assert session.run.env_vars == {"A": "1"}
        assert session.run.timeout_seconds == 30
        assert session.run.combine is True


@pytest.mark.parametrize("step", ["coverage_args", "read_fail_under"])
def test_folder_is_removed_when_preparing_fails(tmp_path: Path, step: str) -> None:
    """A failing step after mkdtemp leaves no folder behind."""
    temp_dir = tmp_path / "temp"
    temp_dir.mkdir()

    with (
        patch(f"{_MODULE}.tempfile.mkdtemp", return_value=str(temp_dir)),
        patch(f"{_MODULE}.{step}", side_effect=RuntimeError("boom")),
        pytest.raises(RuntimeError, match="boom"),
    ):
        with coverage_session(_target(tmp_path), _SELECTION):
            pass

    assert not temp_dir.exists()


def test_folder_is_removed_when_the_body_raises(tmp_path: Path) -> None:
    """An error inside the block still cleans up."""
    with pytest.raises(RuntimeError, match="boom"):
        with coverage_session(_target(tmp_path), _SELECTION) as session:
            raise RuntimeError("boom")

    assert not os.path.exists(session.run.temp_dir)


@pytest.mark.parametrize("keep", [True, False])
def test_keep_temp_files(tmp_path: Path, keep: bool) -> None:
    """The folder stays only when asked to."""
    temp_dir = tmp_path / "temp"
    temp_dir.mkdir()

    with patch(f"{_MODULE}.tempfile.mkdtemp", return_value=str(temp_dir)):
        with coverage_session(
            _target(tmp_path), _SELECTION, keep_temp_files=keep
        ) as session:
            assert session.run.temp_dir == str(temp_dir)

    assert temp_dir.exists() is keep


def test_leaving_the_block_does_not_finish(tmp_path: Path) -> None:
    """Saved data changes only through finish."""
    with patch(f"{_MODULE}.finish_coverage_run") as mock_finish:
        with coverage_session(_target(tmp_path), _SELECTION):
            pass

    mock_finish.assert_not_called()


@pytest.mark.parametrize("has_report", [True, False])
def test_finish_reads_the_report_only_with_a_pytest_report(
    tmp_path: Path, has_report: bool
) -> None:
    """Without a parsed pytest report, the coverage JSON proves nothing."""
    report = MagicMock() if has_report else None
    verdict = _verdict()
    data: dict[str, Any] = {"files": {}}

    with (
        patch(f"{_MODULE}.read_coverage_report", return_value=data) as mock_read,
        patch(f"{_MODULE}.finish_coverage_run") as mock_finish,
    ):
        with coverage_session(_target(tmp_path), _SELECTION) as session:
            finished = session.finish(report, verdict)

    assert mock_read.call_count == int(has_report)
    mock_finish.assert_called_once_with(
        session.run, data if has_report else None, report, verdict
    )
    assert finished is mock_finish.return_value
