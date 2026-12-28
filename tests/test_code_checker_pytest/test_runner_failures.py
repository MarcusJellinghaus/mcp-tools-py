"""Return values and log records of the failure paths of run_tests."""

import logging
import os
import sys
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_tools_py.code_checker_pytest.models import PytestReport, Summary
from mcp_tools_py.code_checker_pytest.runners import check_code_with_pytest, run_tests
from mcp_tools_py.code_checker_pytest.verdict import (
    FailureKind,
    PytestRun,
    RunFailure,
    RunStatus,
    RunVerdict,
)
from mcp_tools_py.code_checker_pytest.workers import WorkersPlan
from tests.conftest import make_command_result

_RUNNERS = "mcp_tools_py.code_checker_pytest.runners"
_REPORT_ARG = "--json-report-file="
_STDOUT = "OUT_MARKER"
_STDERR = "ERR_MARKER"
_DETAIL = f" stderr: {_STDERR} stdout: {_STDOUT}"


@pytest.fixture(autouse=True)
def _not_nested(monkeypatch: pytest.MonkeyPatch) -> None:
    """A set depth logs "Detected nested pytest execution" at WARNING."""
    monkeypatch.delenv("PYTEST_SUBPROCESS_DEPTH", raising=False)


_REAL_ISFILE = os.path.isfile


def _report_file(exists: bool) -> Any:
    """Patch os.path.isfile for the report file only; config lookups stay real."""

    def isfile(path: str) -> bool:
        if str(path).endswith("pytest_result.json"):
            return exists
        return _REAL_ISFILE(path)

    return patch(f"{_RUNNERS}.os.path.isfile", side_effect=isfile)


def _run(tmp_path: Path, command_result: Any, report_exists: bool = False) -> PytestRun:
    """Call run_tests with the subprocess and the report file mocked."""
    with (
        patch(f"{_RUNNERS}.execute_command", return_value=command_result),
        _report_file(report_exists),
    ):
        return run_tests(str(tmp_path), "tests", sys.executable)


def _failure(run: PytestRun) -> RunFailure:
    assert run.failure is not None
    assert run.report is None
    return run.failure


def _report() -> PytestReport:
    return PytestReport(
        created=0.0,
        duration=0.1,
        exitcode=5,
        root="/project",
        environment={},
        summary=Summary(collected=0, total=0),
    )


def _records(caplog: pytest.LogCaptureFixture, level: int) -> list[logging.LogRecord]:
    return [r for r in caplog.records if r.name == _RUNNERS and r.levelno >= level]


def test_timeout_wins_over_execution_error(tmp_path: Path) -> None:
    result = make_command_result(
        return_code=1, timed_out=True, execution_error="timed out"
    )

    run = _run(tmp_path, result)

    failure = _failure(run)
    assert failure.kind is FailureKind.TIMEOUT
    assert failure.message == "Subprocess timed out after 300 seconds."
    assert run.exit_code is None


@pytest.mark.parametrize(
    ("code", "report_exists", "head"),
    [
        (3, True, "Internal Error: "),
        (4, True, "Usage Error: "),
        (6, True, "Plugin Error: "),
        (1, False, "Test execution completed but no report file was generated."),
    ],
    ids=["exit3", "exit4", "exit6", "no_report_file"],
)
def test_failure_keeps_detail_and_command_in_problems_only(
    tmp_path: Path, code: int, report_exists: bool, head: str
) -> None:
    result = make_command_result(return_code=code, stdout=_STDOUT, stderr=_STDERR)

    run = _run(tmp_path, result, report_exists)

    failure = _failure(run)
    assert failure.kind is FailureKind.ERROR
    assert failure.message.startswith(head)
    assert _STDERR not in failure.message
    assert _STDOUT not in failure.message
    problems = run.verdict.problems
    assert problems[0] == failure.message + _DETAIL
    assert problems[1].startswith("Command: ")
    assert "-m pytest" in problems[1]
    assert _REPORT_ARG not in problems[1]
    assert len(problems) == 2
    assert run.verdict.status is RunStatus.ERROR
    assert run.verdict.exit_code == 0
    assert run.exit_code == code
    assert failure.stderr == _STDERR


def test_exit_4_with_bad_m_sets_marker_error(tmp_path: Path) -> None:
    line = "ERROR: Unknown marker(s) in '-m' expression: unit."
    result = make_command_result(return_code=4, stderr=f"noise\n{line}\n")

    run = _run(tmp_path, result, report_exists=True)

    assert _failure(run).marker_error == line
    assert _failure(run).stderr == f"noise\n{line}\n"


def test_missing_pytest_has_no_detail(tmp_path: Path) -> None:
    result = make_command_result(return_code=1, stderr="No module named pytest")

    run = _run(tmp_path, result)

    failure = _failure(run)
    assert failure.kind is FailureKind.ERROR
    assert "pytest is not installed" in failure.message
    assert run.verdict.problems[0] == failure.message
    assert run.verdict.problems[1].startswith("Command: ")
    assert failure.stderr == "No module named pytest"


def test_unreadable_report_is_error_with_command(tmp_path: Path) -> None:
    result = make_command_result(return_code=0, stderr=_STDERR)

    with (
        patch(f"{_RUNNERS}.read_file", return_value="{}"),
        patch(f"{_RUNNERS}.parse_pytest_report", side_effect=ValueError("bad")),
    ):
        run = _run(tmp_path, result, report_exists=True)

    failure = _failure(run)
    assert failure.kind is FailureKind.ERROR
    assert failure.message == "bad"
    assert run.verdict.problems[0] == "bad"
    assert run.verdict.problems[1].startswith("Command: ")
    assert run.exit_code == 0
    assert failure.stderr == _STDERR


def test_malformed_report_is_error_with_command(tmp_path: Path) -> None:
    result = make_command_result(return_code=0, stderr=_STDERR)

    with (
        patch(f"{_RUNNERS}.read_file", return_value="{}"),
        patch(f"{_RUNNERS}.parse_pytest_report", side_effect=AttributeError("no get")),
    ):
        run = _run(tmp_path, result, report_exists=True)

    failure = _failure(run)
    assert failure.kind is FailureKind.ERROR
    assert run.verdict.problems[0] == "no get"
    assert run.verdict.problems[1].startswith("Command: ")
    assert run.exit_code == 0
    assert failure.stderr == _STDERR


def test_execute_command_exception_keeps_command_and_records(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    (tmp_path / "tests").mkdir()
    caplog.set_level(logging.DEBUG)

    with patch(f"{_RUNNERS}.execute_command", side_effect=OSError("spawn failed")):
        run = check_code_with_pytest(str(tmp_path), sys.executable)

    failure = _failure(run)
    assert failure.kind is FailureKind.ERROR
    assert failure.message == "spawn failed"
    assert failure.stderr is None
    assert run.exit_code is None
    problems = run.verdict.problems
    assert problems[0] == "spawn failed"
    assert problems[1].startswith("Command: ")
    assert "-m pytest" in problems[1]
    assert _REPORT_ARG not in problems[1]
    assert len(problems) == 2
    records = _records(caplog, logging.WARNING)
    messages = [r.getMessage() for r in records]
    assert messages[0] == "Pytest execution failed"
    assert messages[1].startswith("Error during pytest execution")
    assert messages[2] == "Pytest code check failed"
    assert len(messages) == 3
    assert records[0].__dict__["error_type"] == "error"


def test_exit_5_is_no_tests_with_skip_report_and_no_records(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    report = _report()
    result = make_command_result(return_code=5, stdout="collected 0 items")
    caplog.set_level(logging.DEBUG)

    with (
        patch(f"{_RUNNERS}.execute_command", return_value=result),
        _report_file(True),
        patch(f"{_RUNNERS}.read_file", return_value="{}"),
        patch(f"{_RUNNERS}.parse_pytest_report", return_value=report),
    ):
        direct = run_tests(str(tmp_path), "tests", sys.executable)
        assert not _records(caplog, logging.WARNING)
        (tmp_path / "tests").mkdir()
        checked = check_code_with_pytest(str(tmp_path), sys.executable)

    failure = _failure(direct)
    assert failure.kind is FailureKind.NO_TESTS
    assert failure.skip_report is report
    assert direct.exit_code == 5
    assert _failure(checked).kind is FailureKind.NO_TESTS
    assert not _records(caplog, logging.ERROR)


@pytest.mark.parametrize(
    ("result", "error_type"),
    [
        (make_command_result(return_code=3, stdout="INTERNALERROR> boom"), "error"),
        (
            make_command_result(timed_out=True, execution_error="timed out"),
            "timeout",
        ),
    ],
    ids=["error", "timeout"],
)
def test_error_records_carry_the_failure_kind(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    result: Any,
    error_type: str,
) -> None:
    (tmp_path / "tests").mkdir()
    caplog.set_level(logging.DEBUG)

    with (
        patch(f"{_RUNNERS}.execute_command", return_value=result),
        _report_file(True),
    ):
        check_code_with_pytest(str(tmp_path), sys.executable)

    records = _records(caplog, logging.WARNING)
    messages = [r.getMessage() for r in records]
    executed = messages.index("Pytest execution failed")
    during = next(
        i for i, m in enumerate(messages) if m.startswith("Error during pytest")
    )
    checked = messages.index("Pytest code check failed")
    assert executed < during < checked
    assert records[executed].__dict__["error_type"] == error_type
    assert records[checked].__dict__["error_type"] == error_type
    assert [r.getMessage() for r in records if r.levelno >= logging.ERROR] == [
        "Pytest execution failed",
        "Pytest code check failed",
    ]


def test_bad_testpaths_is_one_error_record(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    error = ValueError("testpaths is not a list")
    caplog.set_level(logging.DEBUG)

    with patch(f"{_RUNNERS}.resolve_test_paths", side_effect=error):
        run = check_code_with_pytest(str(tmp_path), sys.executable)

    failure = _failure(run)
    assert failure.kind is FailureKind.ERROR
    assert failure.message == str(error)
    assert run.verdict.problems == [str(error)]
    assert run.exit_code is None
    assert failure.stderr is None
    errors = _records(caplog, logging.ERROR)
    assert [r.getMessage() for r in errors] == ["Pytest code check failed"]
    assert errors[0].__dict__["error_type"] == "error"


def test_failure_from_run_tests_gets_the_notes(tmp_path: Path) -> None:
    message = "Internal Error: boom."
    failed = PytestRun(
        RunVerdict(RunStatus.ERROR, [message, "Command: python -m pytest"], 0),
        3,
        failure=RunFailure(FailureKind.ERROR, message),
    )
    plan = WorkersPlan(None, True, "workers: serial (config.toml)")

    with (
        patch(f"{_RUNNERS}.run_tests", return_value=failed),
        patch(f"{_RUNNERS}.resolve_test_paths", return_value=(["tests"], "NOTE")),
        patch(f"{_RUNNERS}.resolve_workers", return_value=plan),
    ):
        run = check_code_with_pytest(str(tmp_path), sys.executable)

    assert run.failure == failed.failure
    assert run.verdict == failed.verdict
    assert run.test_paths_note == "NOTE"
    assert run.workers_note == "workers: serial (config.toml)"
    assert run.workers_serial is True


def test_run_tests_bad_testpaths_raises_and_removes_temp_folder(
    tmp_path: Path,
) -> None:
    temp_dir = tmp_path / "pytest_runner_x"

    def mkdtemp(**_kwargs: Any) -> str:
        temp_dir.mkdir()
        return str(temp_dir)

    execute = MagicMock()
    with (
        patch(f"{_RUNNERS}.tempfile.mkdtemp", side_effect=mkdtemp),
        patch(f"{_RUNNERS}.resolve_test_paths", side_effect=ValueError("bad")),
        patch(f"{_RUNNERS}.execute_command", execute),
        pytest.raises(ValueError, match="bad"),
    ):
        run_tests(str(tmp_path), None, sys.executable, keep_temp_files=False)

    assert not os.path.exists(temp_dir)
    execute.assert_not_called()
