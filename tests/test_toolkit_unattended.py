"""Tests for the `test@unattended` pytest groups of the toolkit."""

import logging
import re
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from mcp_coder_utils.toolkit import ActionRequest, ActionResult

from mcp_tools_py.code_checker_pytest.models import (
    Collector,
    PytestReport,
    Summary,
    Test,
)
from mcp_tools_py.code_checker_pytest.verdict import RunStatus
from mcp_tools_py.toolkit import UNATTENDED_EXCLUDED_MARKERS, PythonToolkit
from mcp_tools_py.toolkit_pytest import resolve_excluded_markers, unattended_groups
from tests._pytest_results import make_pytest_results

_REGISTERED_MARKERS = "mcp_tools_py.toolkit._registered_markers"
_PYTEST = "mcp_tools_py.toolkit_pytest.check_code_with_pytest"
_COLLECT_MARKS = "mcp_tools_py.toolkit_pytest.collect_marks"
_LOGGER = "mcp_tools_py.toolkit_pytest"
_EXCLUDED_MESSAGE = (
    'pytest marker "integration": no tests selected - its 2 tests also carry'
    ' "claude_cli_integration" (excluded). Remove the marker or the second tag'
)
_NO_TESTS = "No Tests Found: pytest did not collect any tests"
_GROUP_LINE = re.compile(r"^\w+: .*\d+\.\d s")


def _report(
    collected: int,
    *,
    passed: int | None = None,
    failed: int | None = None,
    tests: list[Test] | None = None,
    collectors: list[Collector] | None = None,
) -> PytestReport:
    return PytestReport(
        created=0.0,
        duration=0.0,
        exitcode=0,
        root="",
        environment={},
        summary=Summary(
            collected=collected, total=collected, passed=passed, failed=failed
        ),
        collectors=collectors,
        tests=tests,
    )


def _passed(count: int = 1) -> dict[str, Any]:
    return make_pytest_results(
        RunStatus.PASSED,
        test_results=_report(count, passed=count),
        summary_text=f"Collected {count} tests in 0.0 seconds",
    )


def _skipped() -> dict[str, Any]:
    return make_pytest_results(RunStatus.ERROR, [_NO_TESTS])


def _timed_out() -> dict[str, Any]:
    return make_pytest_results(
        RunStatus.ERROR,
        [
            "Subprocess timed out after 1800 seconds.",
            "Command: python -m pytest",
        ],
        timed_out=True,
    )


def _failing(nodeid: str) -> dict[str, Any]:
    failing = Test(nodeid=nodeid, lineno=1, keywords=[], outcome="failed")
    return make_pytest_results(
        RunStatus.FAILED,
        test_results=_report(1, failed=1, tests=[failing]),
        summary_text="Collected 1 tests in 0.0 seconds",
    )


def _failed_collectors(collectors: list[Collector]) -> dict[str, Any]:
    return make_pytest_results(
        RunStatus.FAILED,
        ["problem"],
        test_results=_report(0, collectors=collectors),
        summary_text="Collected 0 tests in 0.0 seconds",
    )


def _collector(nodeid: str, longrepr: str = "E   ImportError: boom") -> Collector:
    return Collector(nodeid=nodeid, outcome="failed", result=[], longrepr=longrepr)


def _run(
    tmp_path: Path,
    registered: list[str] | ActionResult,
    results: list[dict[str, Any]],
    marks: dict[str, list[str]] | str | None = None,
    config: dict[str, Any] | None = None,
) -> tuple[ActionResult, MagicMock, MagicMock]:
    """Run `test@unattended` with pytest and the marker collection mocked.

    `config` is the toolkit's own config section.

    Returns:
        The result, the `check_code_with_pytest` mock and the `collect_marks` mock.
    """
    request = ActionRequest(
        action="test", depth="unattended", project_dir=tmp_path, params={}
    )
    with (
        patch(_REGISTERED_MARKERS, return_value=registered),
        patch(_PYTEST, side_effect=results) as mock_pytest,
        patch(
            _COLLECT_MARKS, return_value=marks if marks is not None else {}
        ) as mock_marks,
    ):
        result = PythonToolkit(config).run(request)
    return result, mock_pytest, mock_marks


def _group_lines(summary: str) -> list[str]:
    return [line for line in summary.splitlines() if _GROUP_LINE.match(line)]


class TestRunUnattended:
    """`test@unattended` runs one pytest invocation per group and merges them."""

    def test_groups_run_in_plan_order_with_same_args(self, tmp_path: Path) -> None:
        registered = ["integration", "git_integration"]
        plan = unattended_groups(registered, UNATTENDED_EXCLUDED_MARKERS)

        result, mock_pytest, _ = _run(tmp_path, registered, [_passed()] * 3)

        assert result.status == "ok"
        calls = mock_pytest.call_args_list
        assert [c.kwargs["markers"] for c in calls] == [m for _, m in plan]
        for call in calls:
            assert call.kwargs["extra_args"] == ["-o", "strict_markers=false"]
            assert call.kwargs["timeout_seconds"] == 1800

    def test_one_skipped_group_keeps_run_ok(self, tmp_path: Path) -> None:
        result, mock_pytest, _ = _run(
            tmp_path,
            ["integration", "git_integration"],
            [_passed(), _skipped(), _passed()],
        )

        assert result.status == "ok"
        assert mock_pytest.call_count == 3
        assert "integration: 0 tests, skipped" in result.summary

    def test_every_group_skipped_is_skipped(self, tmp_path: Path) -> None:
        result, _, _ = _run(tmp_path, ["integration"], [_skipped(), _skipped()])

        assert result.status == "skipped"
        assert "\n" not in result.summary
        assert result.summary.startswith("pytest: no tests selected in any group")
        assert (
            'pytest marker "integration": registered, but no test uses it'
            in result.summary
        )

    def test_timeout_stops_run_and_keeps_earlier_findings(self, tmp_path: Path) -> None:
        result, mock_pytest, _ = _run(
            tmp_path,
            ["integration", "git_integration"],
            [_failing("tests/test_a.py::test_x"), _timed_out(), _passed()],
        )

        assert result.status == "error"
        assert mock_pytest.call_count == 2
        assert result.summary.startswith(
            "pytest (group integration) timed out after 1800 s (test default 1800 s)"
        )
        assert "unit: 1 tests, findings" in result.summary
        assert "Not run: git_integration" in result.summary
        assert "integration: timed out" not in result.summary
        assert "\n" not in result.summary
        assert "Command:" not in result.summary
        assert "Command:" in result.raw
        assert [f.key for f in result.findings] == ["tests/test_a.py::test_x"]
        assert "tests/test_a.py::test_x" in result.fix_text

    def test_group_error_is_named_by_group(self, tmp_path: Path) -> None:
        crashed = make_pytest_results(
            RunStatus.ERROR,
            ["Error running pytest: boom"],
            error_message="Error running pytest: boom",
            stderr="",
        )

        result, mock_pytest, _ = _run(tmp_path, ["integration"], [_passed(), crashed])

        assert result.status == "error"
        assert mock_pytest.call_count == 2
        assert result.summary.startswith(
            "pytest (group integration): Error running pytest: boom"
        )
        assert "unit: 1 tests, ok" in result.summary
        assert "\n" not in result.summary

    def test_suspicious_group_is_ok_not_verified(self, tmp_path: Path) -> None:
        suspicious = make_pytest_results(
            RunStatus.SUSPICIOUS,
            test_results=_report(2),
            summary_text="Collected 2 tests in 0.0 seconds",
        )

        result, _, _ = _run(tmp_path, ["integration"], [suspicious, _passed()])

        assert result.status == "ok"
        assert "unit: 2 tests, ok (not verified)" in result.summary

    def test_failed_collector_line_carries_count(self, tmp_path: Path) -> None:
        results = _failed_collectors([_collector("tests/test_broken.py")])

        result, _, _ = _run(tmp_path, ["integration"], [_passed(), results])

        assert result.status == "findings"
        line = next(
            line
            for line in result.summary.splitlines()
            if line.startswith("integration:")
        )
        assert "findings" in line
        assert "1 collector failed" in line

    def test_findings_in_one_group_is_findings(self, tmp_path: Path) -> None:
        result, _, _ = _run(
            tmp_path,
            ["integration"],
            [_passed(), _failing("tests/test_b.py::test_y")],
        )

        assert result.status == "findings"
        assert "tests/test_b.py::test_y" in result.fix_text

    def test_same_xdist_finding_in_two_groups_is_one(self, tmp_path: Path) -> None:
        longrepr = "Different tests were collected between gw0 and gw1."
        xdist = _failed_collectors(
            [_collector("gw0", longrepr), _collector("gw1", longrepr)]
        )

        result, _, _ = _run(tmp_path, ["integration"], [xdist, xdist])

        assert result.status == "findings"
        assert [f.key for f in result.findings] == ["pytest|collection|xdist"]

    def test_marker_read_failure_is_error_without_pytest(self, tmp_path: Path) -> None:
        failed = ActionResult(
            status="error",
            summary="pytest: Could not read the project's pytest markers: boom",
            raw="Could not read the project's pytest markers: boom",
        )

        result, mock_pytest, _ = _run(tmp_path, failed, [])

        assert result.status == "error"
        assert result.summary == (
            "pytest: Could not read the project's pytest markers: boom"
        )
        assert result.raw == "Could not read the project's pytest markers: boom"
        mock_pytest.assert_not_called()

    def test_logs_plan_then_one_record_per_group(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        with caplog.at_level(logging.INFO, logger="mcp_tools_py.toolkit_pytest"):
            _run(tmp_path, ["integration"], [_passed(), _passed(2)])

        messages = [
            r.getMessage()
            for r in caplog.records
            if r.name == "mcp_tools_py.toolkit_pytest"
        ]
        assert len(messages) == 3
        assert "2 pytest groups" in messages[0]
        assert "unit, integration" in messages[0]
        assert messages[1].startswith("unit: 1 tests, ok")
        assert messages[2].startswith("integration: 2 tests, ok")

    def test_external_markers_override_replaces_default(self, tmp_path: Path) -> None:
        config = {"external-markers": ["mssql_integration"]}

        result, mock_pytest, _ = _run(
            tmp_path,
            ["integration", "mssql_integration"],
            [_passed(), _passed()],
            config=config,
        )

        assert result.status == "ok"
        assert [c.kwargs["markers"] for c in mock_pytest.call_args_list] == [
            ["not integration", "not mssql_integration"],
            ["integration", "not mssql_integration"],
        ]
        assert [line.split(":")[0] for line in _group_lines(result.summary)] == [
            "unit",
            "integration",
        ]

    def test_empty_external_markers_excludes_nothing(self, tmp_path: Path) -> None:
        result, mock_pytest, _ = _run(
            tmp_path,
            ["integration"],
            [_passed(), _passed()],
            config={"external-markers": []},
        )

        assert result.status == "ok"
        unit_call = mock_pytest.call_args_list[0]
        assert unit_call.kwargs["markers"] == ["not integration"]

    def test_invalid_external_markers_is_error_without_pytest(
        self, tmp_path: Path
    ) -> None:
        result, mock_pytest, _ = _run(
            tmp_path,
            ["integration"],
            [],
            config={"external-markers": "mssql_integration"},
        )

        assert result.status == "error"
        assert "external-markers" in result.summary
        mock_pytest.assert_not_called()


class TestResolveExcludedMarkers:
    """`resolve_excluded_markers` reads `external-markers` from the toolkit config."""

    def test_unset_key_gives_copy_of_default(self) -> None:
        resolved = resolve_excluded_markers({}, UNATTENDED_EXCLUDED_MARKERS)

        assert resolved == UNATTENDED_EXCLUDED_MARKERS
        assert resolved is not UNATTENDED_EXCLUDED_MARKERS

    def test_names_become_not_entries(self) -> None:
        resolved = resolve_excluded_markers(
            {"external-markers": ["mssql_integration"]}, UNATTENDED_EXCLUDED_MARKERS
        )

        assert resolved == ["not mssql_integration"]

    def test_empty_list_excludes_nothing(self) -> None:
        resolved = resolve_excluded_markers(
            {"external-markers": []}, UNATTENDED_EXCLUDED_MARKERS
        )

        assert resolved == []

    @pytest.mark.parametrize(
        "value",
        ["mssql_integration", [1], [""], ["a or b"], ["not x"], ["and"]],
    )
    def test_invalid_value_gives_error_message(self, value: object) -> None:
        resolved = resolve_excluded_markers(
            {"external-markers": value}, UNATTENDED_EXCLUDED_MARKERS
        )

        assert isinstance(resolved, str)
        assert "external-markers" in resolved


def _warnings(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [
        r.getMessage()
        for r in caplog.records
        if r.name == _LOGGER and r.levelno == logging.WARNING
    ]


def _errors(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno >= logging.ERROR]


def _summary_line(summary: str, name: str) -> str:
    return next(line for line in summary.splitlines() if line.startswith(f"{name}:"))


class TestEmptyGroupWarning:
    """An empty integration group logs one WARNING naming the reason."""

    def test_excluded_carriers_give_one_warning_and_summary_reason(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        marks = {
            "tests/test_a.py::test_1": ["integration", "claude_cli_integration"],
            "tests/test_a.py::test_2": ["claude_cli_integration", "integration"],
        }

        with caplog.at_level(logging.WARNING):
            result, _, _ = _run(
                tmp_path, ["integration"], [_passed(), _skipped()], marks
            )

        assert _warnings(caplog) == [_EXCLUDED_MESSAGE]
        assert not _errors(caplog)
        assert result.status == "ok"
        assert _summary_line(result.summary, "integration").endswith(
            f" - {_EXCLUDED_MESSAGE}"
        )

    def test_empty_unit_group_gets_no_warning_or_collection(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        with caplog.at_level(logging.WARNING):
            result, _, mock_marks = _run(
                tmp_path, ["integration"], [_skipped(), _passed()]
            )

        assert result.status == "ok"
        assert not _warnings(caplog)
        mock_marks.assert_not_called()

    def test_two_empty_groups_share_one_collection(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        with caplog.at_level(logging.WARNING):
            _, _, mock_marks = _run(
                tmp_path,
                ["integration", "git_integration"],
                [_passed(), _skipped(), _skipped()],
            )

        mock_marks.assert_called_once()
        assert mock_marks.call_args.args[1:] == (
            ["integration", "git_integration"],
            ["-o", "strict_markers=false"],
        )
        assert _warnings(caplog) == [
            'pytest marker "integration": registered, but no test uses it'
            " - remove it from the markers list",
            'pytest marker "git_integration": registered, but no test uses it'
            " - remove it from the markers list",
        ]

    def test_failed_collection_gives_reason_unknown(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        with caplog.at_level(logging.WARNING):
            _run(
                tmp_path,
                ["integration"],
                [_passed(), _skipped()],
                "could not collect the tests' markers: boom",
            )

        warnings = _warnings(caplog)
        assert len(warnings) == 1
        assert (
            "no tests selected (reason unknown: could not collect the tests'"
            " markers: boom)" in warnings[0]
        )

    def test_mixed_carriers_give_one_warning_with_both_counts(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        marks = {
            "tests/test_a.py::test_1": ["git_integration", "claude_cli_integration"],
            "tests/test_a.py::test_2": ["git_integration", "integration"],
            "tests/test_a.py::test_3": ["git_integration", "integration"],
        }

        with caplog.at_level(logging.WARNING):
            _run(
                tmp_path,
                ["integration", "git_integration"],
                [_passed(), _passed(), _skipped()],
                marks,
            )

        assert _warnings(caplog) == [
            'pytest marker "git_integration": no tests selected - of its 3 tests,'
            ' 1 also carries "claude_cli_integration" (excluded), 2 already run'
            ' in group "integration"'
        ]
        assert not _errors(caplog)

    def test_collection_selecting_tests_gives_reason_unknown(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        marks = {"tests/test_a.py::test_1": ["integration"]}

        with caplog.at_level(logging.WARNING):
            _run(tmp_path, ["integration"], [_passed(), _skipped()], marks)

        warnings = _warnings(caplog)
        assert len(warnings) == 1
        assert "reason unknown: the diagnostic collection selects tests" in warnings[0]

    def test_every_group_skipped_stays_skipped(self, tmp_path: Path) -> None:
        result, _, _ = _run(tmp_path, ["integration"], [_skipped(), _skipped()])

        assert result.status == "skipped"


class TestRunUnattendedRealRun:
    """A real `test@unattended` run with two registered integration markers."""

    def test_two_marker_test_runs_once(
        self,
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.delenv("PYTEST_SUBPROCESS_DEPTH", raising=False)
        (tmp_path / "pyproject.toml").write_text(
            "[tool.pytest.ini_options]\n"
            "markers = [\n"
            '    "integration: integration tests",\n'
            '    "git_integration: git tests",\n'
            "]\n"
        )
        (tmp_path / "tests").mkdir()
        (tmp_path / "tests" / "test_x.py").write_text(
            "import pytest\n\n\n"
            "def test_plain():\n    assert True\n\n\n"
            "@pytest.mark.integration\n"
            "@pytest.mark.git_integration\n"
            "def test_both():\n    assert True\n\n\n"
            "@pytest.mark.llm_integration\n"
            "def test_llm():\n    assert False\n"
        )
        request = ActionRequest(
            action="test", depth="unattended", project_dir=tmp_path, params={}
        )

        with caplog.at_level(logging.WARNING):
            result = PythonToolkit().run(request)

        assert result.status == "ok", result.summary
        lines = _group_lines(result.summary)
        assert lines[0].startswith("unit: 1 tests, ok")
        assert lines[1].startswith("integration: 1 tests, ok")
        assert lines[2].startswith("git_integration: 0 tests, skipped")
        assert 'already runs in group "integration"' in lines[2]
        assert len(_warnings(caplog)) == 1, caplog.text
        assert not _errors(caplog), caplog.text


class TestUnattendedGroups:
    """`unattended_groups` plans one unit group plus one per integration marker."""

    def test_no_registered_markers_gives_only_unit_group(self) -> None:
        groups = unattended_groups([], UNATTENDED_EXCLUDED_MARKERS)

        assert groups == [("unit", UNATTENDED_EXCLUDED_MARKERS)]

    def test_groups_follow_registered_order_with_unit_first(self) -> None:
        groups = unattended_groups(
            ["integration", "git_integration", "llm_integration", "slow"],
            ["not llm_integration"],
        )

        assert groups == [
            (
                "unit",
                ["not integration", "not git_integration", "not llm_integration"],
            ),
            ("integration", ["integration", "not llm_integration"]),
            (
                "git_integration",
                ["git_integration", "not llm_integration", "not integration"],
            ),
        ]

    def test_later_group_excludes_every_earlier_marker_group(self) -> None:
        groups = unattended_groups(
            ["a_integration", "b_integration", "c_integration"], []
        )

        assert groups[1] == ("a_integration", ["a_integration"])
        assert groups[2] == ("b_integration", ["b_integration", "not a_integration"])
        assert groups[3] == (
            "c_integration",
            ["c_integration", "not a_integration", "not b_integration"],
        )

    def test_registered_excluded_marker_gets_no_group_and_one_unit_entry(
        self,
    ) -> None:
        groups = unattended_groups(
            ["llm_integration", "integration"], ["not llm_integration"]
        )

        assert [name for name, _ in groups] == ["unit", "integration"]
        unit_markers = groups[0][1]
        assert unit_markers.count("not llm_integration") == 1
        assert unit_markers == ["not integration", "not llm_integration"]

    def test_unregistered_excluded_marker_stays_in_every_filter(self) -> None:
        groups = unattended_groups(
            ["integration", "git_integration"], ["not jenkins_integration"]
        )

        assert len(groups) == 3
        for _, markers in groups:
            assert "not jenkins_integration" in markers

    def test_duplicate_registered_names_give_one_group(self) -> None:
        groups = unattended_groups(["integration", "integration"], [])

        assert groups == [
            ("unit", ["not integration"]),
            ("integration", ["integration"]),
        ]

    def test_non_integration_markers_give_no_group_or_unit_entry(self) -> None:
        groups = unattended_groups(["slow", "skip"], ["not llm_integration"])

        assert groups == [("unit", ["not llm_integration"])]
