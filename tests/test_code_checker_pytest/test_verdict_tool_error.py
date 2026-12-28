"""Tests for run_is_tool_error: which pytest runs are MCP errors."""

import pytest

from mcp_tools_py.code_checker_pytest.models import (
    ErrorContext,
    PytestReport,
    Summary,
)
from mcp_tools_py.code_checker_pytest.verdict import (
    FailureKind,
    PytestRun,
    RunFailure,
    RunStatus,
    RunVerdict,
    run_is_tool_error,
)


def _report(exit_code: int = 0, error_message: str = "") -> PytestReport:
    ctx = (
        ErrorContext(
            exit_code=exit_code,
            exit_code_meaning="",
            error_message=error_message,
            suggestion="",
        )
        if exit_code
        else None
    )
    return PytestReport(
        created=0.0,
        duration=1.0,
        exitcode=exit_code,
        root="/tmp",
        environment={},
        summary=Summary(collected=1, total=1),
        error_context=ctx,
    )


def _run(status: RunStatus, exit_code: int = 0, error_message: str = "") -> PytestRun:
    verdict = RunVerdict(status, [], exit_code)
    return PytestRun(verdict, exit_code, report=_report(exit_code, error_message))


def _is_error(
    run: PytestRun,
    *,
    collect_only: bool = False,
    coverage_requested: bool = False,
    has_coverage_data: bool = False,
) -> bool:
    return run_is_tool_error(
        run,
        collect_only=collect_only,
        coverage_requested=coverage_requested,
        has_coverage_data=has_coverage_data,
    )


_PASSED = _run(RunStatus.PASSED)
_FAILED = _run(RunStatus.FAILED, 1)
_COLLECTION_ERROR = _run(RunStatus.ERROR, 2, "Interrupted: 1 error during collection")


def test_no_report_is_an_error() -> None:
    """A run without a report delivered nothing."""
    failure = RunFailure(FailureKind.NO_TESTS, "no tests ran")
    run = PytestRun(RunVerdict(RunStatus.ERROR, [], 0), 5, failure=failure)
    assert _is_error(run)


@pytest.mark.parametrize("run", [_PASSED, _FAILED], ids=["passed", "failed"])
def test_passed_or_failed_is_not_an_error(run: PytestRun) -> None:
    """Passing and failing tests are results."""
    assert not _is_error(run)


def test_suspicious_is_an_error() -> None:
    """Collected tests without any outcome were not verified."""
    assert _is_error(_run(RunStatus.SUSPICIOUS))


def test_suspicious_with_collect_only_is_not_an_error() -> None:
    """--collect-only runs no test, by design."""
    assert not _is_error(_run(RunStatus.SUSPICIOUS), collect_only=True)


def test_error_exit_1_is_not_an_error() -> None:
    """Exit 1 without a failed test: collectors failed or a threshold was missed."""
    assert not _is_error(_run(RunStatus.ERROR, 1))


def test_error_exit_2_during_collection_is_not_an_error() -> None:
    """Collection errors are findings."""
    assert not _is_error(_COLLECTION_ERROR)


def test_error_exit_2_interrupted_is_an_error() -> None:
    """Exit 2 without collection errors is an interruption."""
    assert _is_error(_run(RunStatus.ERROR, 2, "KeyboardInterrupt"))


@pytest.mark.parametrize(
    "run, collect_only, expected",
    [
        (_PASSED, False, True),
        (_run(RunStatus.SUSPICIOUS), True, True),
        (_FAILED, False, False),
        (_COLLECTION_ERROR, False, False),
    ],
    ids=["passed", "collect_only", "failed", "collection_error"],
)
def test_coverage_without_data(
    run: PytestRun, collect_only: bool, expected: bool
) -> None:
    """Missing coverage data is an error only when nothing else explains it."""
    assert (
        _is_error(
            run,
            collect_only=collect_only,
            coverage_requested=True,
            has_coverage_data=False,
        )
        is expected
    )


def test_coverage_with_data_passed_is_not_an_error() -> None:
    """A passing coverage run with data delivered what was asked."""
    assert not _is_error(_PASSED, coverage_requested=True, has_coverage_data=True)
