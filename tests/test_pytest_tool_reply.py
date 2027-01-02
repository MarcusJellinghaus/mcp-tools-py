"""Tests of the ``run_pytest_check`` reply builder."""

from pathlib import Path
from unittest.mock import MagicMock

from mcp_tools_py.checker_tools.pytest_tool import build_pytest_reply
from mcp_tools_py.code_checker_pytest.coverage import RunOutcome, no_report_message
from mcp_tools_py.code_checker_pytest.coverage_store import FinishedRun
from mcp_tools_py.code_checker_pytest.models import SanitizedArgs
from mcp_tools_py.code_checker_pytest.pytest_config import effective_config
from mcp_tools_py.code_checker_pytest.verdict import (
    FailureKind,
    PytestRun,
    RunFailure,
    RunStatus,
    RunVerdict,
)


def test_reply_orders_workers_note_result_and_digest(tmp_path: Path) -> None:
    """A run without coverage data ends with the no-report message and notes."""
    checker_tools = MagicMock()
    checker_tools._format_pytest_result_with_details.return_value = "RESULT"
    run = PytestRun(
        verdict=RunVerdict(RunStatus.ERROR, ["timed out"], 0),
        exit_code=None,
        failure=RunFailure(FailureKind.TIMEOUT, "timed out"),
        workers_note="WORKERS NOTE",
    )
    outcome = RunOutcome(failed_collectors=0, failed_tests=0, generic_warning=False)
    finished = FinishedRun(None, "selection: all", outcome, ["FINISHED NOTE"], None)

    reply = build_pytest_reply(
        checker_tools,
        run,
        SanitizedArgs(cleaned_args=[], verbosity=0, notes=[]),
        effective_config(str(tmp_path), None, [], None),
        finished,
        max_modules=10,
    )

    positions = [
        reply.index(part)
        for part in (
            "WORKERS NOTE",
            "RESULT",
            no_report_message(0),
            "FINISHED NOTE",
        )
    ]
    assert positions == sorted(positions)
