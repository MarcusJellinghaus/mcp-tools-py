"""Test helper for hand-built check_code_with_pytest results."""

from typing import Any

from mcp_tools_py.code_checker_pytest.models import PytestReport, Summary
from mcp_tools_py.code_checker_pytest.verdict import (
    FailureKind,
    PytestRun,
    RunFailure,
    RunStatus,
    RunVerdict,
)


def make_pytest_results(
    status: RunStatus = RunStatus.PASSED,
    problems: list[str] | None = None,
    *,
    summary: dict[str, Any] | None = None,
    report: PytestReport | None = None,
    failure: RunFailure | None = None,
    verdict: RunVerdict | None = None,
    exit_code: int | None = None,
    test_paths_note: str | None = None,
    workers_note: str | None = None,
    workers_serial: bool = False,
) -> PytestRun:
    """Hand-built check_code_with_pytest result.

    The verdict defaults to `RunVerdict(status, problems or [], 0)`. With
    neither `report` nor `failure`, an ERROR status gets an ERROR failure
    carrying the first problem; any other status gets a minimal report whose
    summary comes from `summary` (`collected` and `total` default to
    `collected`, `duration` goes to the report).
    """
    problems = problems or []
    if verdict is None:
        verdict = RunVerdict(status, problems, 0)
    if report is None and failure is None:
        if status is RunStatus.ERROR:
            failure = RunFailure(FailureKind.ERROR, problems[0] if problems else "")
        else:
            counts = dict(summary or {})
            duration = counts.pop("duration", 0.0)
            collected = counts.pop("collected", 0)
            total = counts.pop("total", collected)
            report = PytestReport(
                created=0.0,
                duration=duration,
                exitcode=exit_code or 0,
                root="",
                environment={},
                summary=Summary(collected=collected, total=total, **counts),
            )
    return PytestRun(
        verdict,
        exit_code,
        report=report,
        failure=failure,
        test_paths_note=test_paths_note,
        workers_note=workers_note,
        workers_serial=workers_serial,
    )
