"""The pytest side of PythonToolkit's `test` action.

Maps a `check_code_with_pytest` result onto an `ActionResult`. Sits below
`mcp_tools_py.toolkit` and never imports it.
"""

from typing import Any

from mcp_coder_utils.toolkit import ActionResult, Finding

from mcp_tools_py.code_checker_pytest.models import PytestReport, Test
from mcp_tools_py.code_checker_pytest.reporting import (
    XDIST_MARKER,
    collectors_failed_line,
)
from mcp_tools_py.code_checker_pytest.verdict import (
    XDIST_HINT,
    RunStatus,
    RunVerdict,
    cap_problems,
    format_error_text,
    format_suspicious_text,
)
from mcp_tools_py.toolkit_checks import _result_from_findings

_FAILED_OUTCOMES = ("failed", "error")
_XDIST_KEY = "pytest|collection|xdist"
# pytest: "Interrupted: N error(s) during collection"
_COLLECTION_INTERRUPTED = "during collection"


def _test_failure_summary(test: Test) -> str:
    """One-line failure summary for a failing or erroring pytest Finding.

    Returns:
        The call stage's crash message, falling back to the setup stage's,
        falling back to the bare outcome.
    """
    if test.call and test.call.crash:
        return test.call.crash.message
    if test.setup and test.setup.crash:
        return test.setup.crash.message
    return test.outcome


def _collector_findings(report: PytestReport) -> list[Finding]:
    """One Finding per failed collector; xdist mismatches collapse into one.

    Returns:
        A Finding per distinct failed collector node id, keyed by it, whose
        message is the last non-empty `longrepr` line; then, if any collector
        failed with an xdist collection mismatch, one `_XDIST_KEY` Finding
        without a path carrying `XDIST_HINT`.
    """
    by_id: dict[str, Finding] = {}
    xdist: Finding | None = None
    for collector in report.collectors or []:
        if collector.outcome not in _FAILED_OUTCOMES:
            continue
        text = collector.longrepr or ""
        if XDIST_MARKER in text:
            xdist = xdist or Finding(
                key=_XDIST_KEY, message=f"{XDIST_MARKER}\n{XDIST_HINT}"
            )
        elif collector.nodeid not in by_id:
            lines = [line.strip() for line in text.splitlines() if line.strip()]
            by_id[collector.nodeid] = Finding(
                key=collector.nodeid,
                message=lines[-1] if lines else "collection failed",
                path=collector.nodeid.split("::")[0],
            )
    return [*by_id.values(), *([xdist] if xdist else [])]


def _is_collection_error(report: PytestReport, verdict: RunVerdict) -> bool:
    """True when an ERROR verdict was caused by collection errors.

    Exit code 1 (tests failed) without any failed/errored test means only
    collectors failed. Exit code 2 is also pytest's KeyboardInterrupt code,
    so it additionally needs pytest's "during collection" line.

    Returns:
        Whether `verdict` is an ERROR that collection errors explain.
    """
    if verdict.status is not RunStatus.ERROR:
        return False
    if verdict.exit_code == 1:
        return True
    output = report.error_context.error_message if report.error_context else ""
    return verdict.exit_code == 2 and _COLLECTION_INTERRUPTED in output


def pytest_action_result(result: dict[str, Any]) -> ActionResult:
    """Map a `check_code_with_pytest` result onto an ActionResult (no notes, no raw).

    Failed collectors become findings too, also when collection errors
    alone made the verdict ERROR (exit 1, or exit 2 "during collection").

    Returns:
        "error" if the verdict is ERROR (other than "no tests found" or one
        caused by failed collectors), or FAILED without any failing/erroring
        test or collector; "skipped" for no tests found; "findings" with one
        Finding per failing/erroring test and per failed collector (one for
        all xdist mismatches); "ok" for PASSED, and for SUSPICIOUS with a
        "Not verified" summary.
    """
    verdict: RunVerdict = result["verdict"]
    report: PytestReport | None = result.get("test_results")

    # Before the `known` gate: a real collection failure arrives as ERROR.
    collector_findings = _collector_findings(report) if report else []
    collection_error = report is not None and _is_collection_error(report, verdict)
    known = (RunStatus.PASSED, RunStatus.FAILED, RunStatus.SUSPICIOUS)
    if report is None or (
        verdict.status not in known and not (collection_error and collector_findings)
    ):
        if any("No Tests Found" in p for p in verdict.problems):
            return ActionResult(status="skipped", summary="\n".join(verdict.problems))
        return ActionResult(status="error", summary=format_error_text(report, verdict))

    summary_text: str = result["summary_text"]
    findings = [
        *(
            Finding(
                key=test.nodeid,
                message=_test_failure_summary(test),
                path=test.nodeid.split("::")[0],
            )
            for test in report.tests or []
            if test.outcome in _FAILED_OUTCOMES
        ),
        *collector_findings,
    ]
    count_line = collectors_failed_line(report)
    count_text = f"{count_line}\n\n" if count_line else ""
    failed_summary = f"{summary_text}\n\n{count_text}{cap_problems(verdict.problems)}"
    if verdict.status is RunStatus.FAILED and not findings:
        return ActionResult(status="error", summary=failed_summary)
    ok_summary = (
        format_suspicious_text(report.summary.collected, report.summary.deselected)
        if verdict.status is RunStatus.SUSPICIOUS
        else summary_text
    )
    return _result_from_findings(
        error=None,
        findings=findings,
        ok_summary=ok_summary,
        findings_summary=failed_summary if count_line else summary_text,
        # Node ids for tests and collectors; the xdist finding has no path.
        locations=[f.key if f.path else None for f in findings],
    )


def unattended_groups(
    registered: list[str], excluded: list[str]
) -> list[tuple[str, list[str]]]:
    """The pytest groups of `test@unattended`, in run order.

    The unit group comes first and is always present: it excludes every
    registered `*integration` marker and keeps every `excluded` entry, also
    those the project doesn't register. Then one group per registered
    `*integration` marker not in `excluded`, in `registered` order; each also
    excludes every earlier marker group, so a test with two markers runs once.

    Args:
        registered: Registered marker names; duplicates are ignored.
        excluded: Filter entries of the form "not <name>".

    Returns:
        `(group_name, markers)` pairs; `markers` is passed as `markers=` to
        `check_code_with_pytest`.
    """
    excluded_names = {m.removeprefix("not ") for m in excluded}
    names = [
        n
        for n in dict.fromkeys(registered)
        if n.endswith("integration") and n not in excluded_names
    ]
    groups = [("unit", [*(f"not {n}" for n in names), *excluded])]
    for i, name in enumerate(names):
        groups.append((name, [name, *excluded, *(f"not {n}" for n in names[:i])]))
    return groups
