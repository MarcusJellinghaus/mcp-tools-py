"""Tests for the coverage run plumbing: flags, env, JSON load, fail_under read."""

import json
import os
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from mcp_tools_py.code_checker_pytest.coverage import (
    _ranges,
    coverage_args,
    format_coverage_digest,
    no_report_message,
    read_coverage_report,
    read_fail_under,
    run_outcome,
    selection_line,
)
from mcp_tools_py.code_checker_pytest.models import Collector, PytestReport, Summary
from mcp_tools_py.code_checker_pytest.pytest_config import effective_config
from mcp_tools_py.code_checker_pytest.verdict import RunStatus, RunVerdict
from tests.conftest import make_command_result
from tests.test_code_checker_pytest._coverage_report import _SELECTION, _file, _report

_EXECUTE = "mcp_tools_py.code_checker_pytest.coverage.execute_command"

_COLLECTOR_WARNING = "⚠ 47 collectors failed — coverage below reflects a partial run"
_TEST_WARNING = "⚠ 2 tests failed — coverage below comes from a run with failures"
_GENERIC_WARNING = (
    "⚠ the pytest run reported an error — coverage below may be incomplete"
)


class TestCoverageArgs:
    """Test the pytest flags and env vars of one coverage run."""

    def test_one_cov_flag_per_source(self, tmp_path: Path) -> None:
        """Each source directory gets its own --cov flag."""
        args, _ = coverage_args(["src", "lib"], str(tmp_path))

        assert [a for a in args if a.startswith("--cov=")] == [
            "--cov=src",
            "--cov=lib",
        ]

    def test_fail_under_zero_is_last(self, tmp_path: Path) -> None:
        """--cov-fail-under=0 comes last so it overrides earlier thresholds."""
        args, _ = coverage_args(["src"], str(tmp_path))

        assert args[-1] == "--cov-fail-under=0"

    def test_artifacts_lie_inside_temp_dir(self, tmp_path: Path) -> None:
        """The JSON report and the data file are files inside temp_dir."""
        temp_dir = str(tmp_path)
        args, env = coverage_args(["src"], temp_dir)

        report = [a for a in args if a.startswith("--cov-report=json:")]
        assert len(report) == 1
        json_path = report[0].removeprefix("--cov-report=json:")
        data_path = env["COVERAGE_FILE"]
        for path in (json_path, data_path):
            assert os.path.dirname(path) == temp_dir
            assert path != temp_dir


class TestReadCoverageReport:
    """Test loading the coverage JSON."""

    def test_valid_file(self, tmp_path: Path) -> None:
        """A valid coverage.json is returned as a dict."""
        data = {"totals": {"percent_covered": 50.0}, "files": {}}
        (tmp_path / "coverage.json").write_text(json.dumps(data), encoding="utf-8")

        assert read_coverage_report(str(tmp_path)) == data

    def test_missing_file(self, tmp_path: Path) -> None:
        """No report file yields None."""
        assert read_coverage_report(str(tmp_path)) is None

    def test_invalid_json(self, tmp_path: Path) -> None:
        """An unparsable report yields None."""
        (tmp_path / "coverage.json").write_text("{not json", encoding="utf-8")

        assert read_coverage_report(str(tmp_path)) is None

    def test_non_object_json(self, tmp_path: Path) -> None:
        """A JSON value that is not an object yields None."""
        (tmp_path / "coverage.json").write_text("[1, 2]", encoding="utf-8")

        assert read_coverage_report(str(tmp_path)) is None


class TestReadFailUnder:
    """Test reading the project's effective fail_under."""

    def test_runs_in_project_dir(self) -> None:
        """The probe runs with cwd=project_dir in the target interpreter."""
        with patch(_EXECUTE) as mock_exec:
            mock_exec.return_value = make_command_result(stdout="80.0\n")

            assert read_fail_under("/some/python", "/proj") == 80.0

            command = mock_exec.call_args.args[0]
            assert command[0] == "/some/python"
            assert mock_exec.call_args.kwargs["cwd"] == "/proj"

    def test_none_configured(self) -> None:
        """coverage reports 0.0 when no threshold is configured."""
        with patch(_EXECUTE) as mock_exec:
            mock_exec.return_value = make_command_result(stdout="0.0\n")

            assert read_fail_under("/some/python", "/proj") == 0.0

    def test_non_zero_exit(self) -> None:
        """A failing probe yields None."""
        with patch(_EXECUTE) as mock_exec:
            mock_exec.return_value = make_command_result(
                return_code=1, stderr="No module named coverage"
            )

            assert read_fail_under("/some/python", "/proj") is None

    def test_timeout(self) -> None:
        """A timed-out probe yields None."""
        with patch(_EXECUTE) as mock_exec:
            mock_exec.return_value = make_command_result(
                return_code=-1,
                timed_out=True,
                execution_error="Process timed out after 30 seconds",
            )

            assert read_fail_under("/some/python", "/proj") is None

    def test_garbage_stdout(self) -> None:
        """Output that is not a number yields None."""
        with patch(_EXECUTE) as mock_exec:
            mock_exec.return_value = make_command_result(stdout="garbage")

            assert read_fail_under("/some/python", "/proj") is None


_INI = "[tool.pytest.ini_options]\n"
_FULL_SUITE = "selection: full suite (no markers, -k or path arguments)"


def _selection(
    root: Path,
    pyproject: str = _INI,
    markers: list[str] | None = None,
    args: list[str] | None = None,
    path_args: list[str] | None = None,
    env_vars: dict[str, str] | None = None,
) -> str:
    """Write *pyproject* as pyproject.toml and render the selection line."""
    (root / "pyproject.toml").write_text(pyproject, encoding="utf-8")
    effective = effective_config(str(root), markers, args or [], env_vars)
    return selection_line(effective, path_args or [])


def _addopts(value: str) -> str:
    """Return an ini_options table with *value* as its ``addopts`` string."""
    return f'{_INI}addopts = "{value}"\n'


class TestSelectionLine:
    """Test the one-line echo of what narrowed the run."""

    def test_full_suite(self, tmp_path: Path) -> None:
        """Nothing narrowing yields the full-suite line."""
        assert _selection(tmp_path) == _FULL_SUITE

    def test_markers_parameter(self, tmp_path: Path) -> None:
        """The markers parameter is joined with 'and'."""
        assert _selection(tmp_path, markers=["a", "b"]) == (
            "selection: markers 'a and b'"
        )

    def test_m_in_cleaned_args(self, tmp_path: Path) -> None:
        """-m in the args is reported when markers is not given."""
        assert _selection(tmp_path, args=["-m", "slow"]) == (
            "selection: markers 'slow'"
        )

    def test_m_equals_form(self, tmp_path: Path) -> None:
        """The -m=X form is recognised."""
        assert _selection(tmp_path, args=["-m=slow"]) == "selection: markers 'slow'"

    def test_m_in_addopts(self, tmp_path: Path) -> None:
        """-m in addopts is reported with its source."""
        line = _selection(tmp_path, _addopts("-n auto -m 'not integration'"))

        assert line == "selection: addopts -m 'not integration'"

    def test_m_in_addopts_list(self, tmp_path: Path) -> None:
        """A list addopts keeps a multi-word -m value whole."""
        line = _selection(tmp_path, f'{_INI}addopts = ["-m", "not slow"]\n')

        assert line == "selection: addopts -m 'not slow'"

    def test_m_in_native_table(self, tmp_path: Path) -> None:
        """-m in a [tool.pytest] addopts list is reported as addopts."""
        line = _selection(tmp_path, '[tool.pytest]\naddopts = ["-m", "not slow"]\n')

        assert line == "selection: addopts -m 'not slow'"

    def test_m_in_pytest_toml(self, tmp_path: Path) -> None:
        """-m in pytest.toml addopts is reported as addopts."""
        (tmp_path / "pytest.toml").write_text(
            '[pytest]\naddopts = ["-m", "not slow"]\n', encoding="utf-8"
        )

        line = _selection(tmp_path)

        assert line == "selection: addopts -m 'not slow'"

    def test_m_in_pytest_addopts_env(self, tmp_path: Path) -> None:
        """-m in PYTEST_ADDOPTS is reported with that source."""
        line = _selection(tmp_path, env_vars={"PYTEST_ADDOPTS": "-m fast"})

        assert line == "selection: PYTEST_ADDOPTS -m 'fast'"

    def test_cleared_addopts(self, tmp_path: Path) -> None:
        """-o addopts= drops the addopts -m."""
        line = _selection(tmp_path, _addopts("-m slow"), args=["-o", "addopts="])

        assert line == _FULL_SUITE

    def test_explicit_empty_m(self, tmp_path: Path) -> None:
        """An explicit empty -m replaces the addopts -m and selects everything."""
        line = _selection(tmp_path, _addopts("-m slow"), args=["-m", ""])

        assert line == _FULL_SUITE

    def test_command_line_m_wins_over_addopts(self, tmp_path: Path) -> None:
        """A command-line marker expression overrides the addopts one."""
        line = _selection(tmp_path, _addopts("-m 'not integration'"), ["slow"])

        assert line == "selection: markers 'slow'"

    def test_extra_args_m_wins_over_markers(self, tmp_path: Path) -> None:
        """extra_args follow the markers -m on the command line, so they win."""
        line = _selection(tmp_path, markers=["slow"], args=["-m", "fast"])

        assert line == "selection: markers 'fast'"

    def test_k_in_args(self, tmp_path: Path) -> None:
        """-k in the args is reported."""
        assert _selection(tmp_path, args=["-k", "install"]) == (
            "selection: -k 'install'"
        )

    def test_k_joined_form(self, tmp_path: Path) -> None:
        """The joined -kfoo form is recognised."""
        assert _selection(tmp_path, args=["-kfoo"]) == "selection: -k 'foo'"

    def test_k_in_addopts(self, tmp_path: Path) -> None:
        """-k in addopts is reported with its source."""
        assert _selection(tmp_path, _addopts("-k install")) == (
            "selection: addopts -k 'install'"
        )

    def test_k_in_pytest_addopts_env(self, tmp_path: Path) -> None:
        """-k in PYTEST_ADDOPTS is reported with that source."""
        line = _selection(tmp_path, env_vars={"PYTEST_ADDOPTS": "-k install"})

        assert line == "selection: PYTEST_ADDOPTS -k 'install'"

    def test_last_value_wins(self, tmp_path: Path) -> None:
        """pytest keeps the last value of a repeated option."""
        assert _selection(tmp_path, args=["-k", "a", "-k", "b"]) == (
            "selection: -k 'b'"
        )

    def test_combined(self, tmp_path: Path) -> None:
        """Several mechanisms are joined with '; '."""
        line = _selection(
            tmp_path, _addopts("-m 'not integration'"), args=["-k", "install"]
        )

        assert line == "selection: addopts -m 'not integration'; -k 'install'"

    def test_path_args(self, tmp_path: Path) -> None:
        """Path arguments are listed."""
        line = _selection(tmp_path, path_args=["tests/a.py", "tests/b.py::test_x"])

        assert line == "selection: paths tests/a.py, tests/b.py::test_x"

    def test_unbalanced_quotes_in_addopts(self, tmp_path: Path) -> None:
        """Unparsable addopts is treated as empty rather than raising."""
        assert _selection(tmp_path, _addopts("-m 'not integration")) == _FULL_SUITE

    def test_pytest_ini_not_read(self, tmp_path: Path) -> None:
        """A pytest.ini wins: no pyproject.toml -m, and the line says so."""
        (tmp_path / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")

        line = _selection(tmp_path, _addopts("-m slow"))

        assert line == f"{_FULL_SUITE}; pytest config is in pytest.ini, not read"

    def test_config_file_not_read(self, tmp_path: Path) -> None:
        """-c other.ini names the file pytest reads instead."""
        line = _selection(tmp_path, _addopts("-m slow"), args=["-c", "other.ini"])

        assert line == f"{_FULL_SUITE}; pytest config is in other.ini, not read"


class TestRanges:
    """Test collapsing line numbers into ranges."""

    def test_collapse(self) -> None:
        """Consecutive runs become a-b, singletons stay single."""
        assert _ranges([1, 2, 3, 5, 7, 8]) == ["1-3", "5", "7-8"]

    def test_empty(self) -> None:
        """No lines yield no ranges."""
        assert not _ranges([])


class TestFormatCoverageDigest:
    """Test the coverage digest appended to the pytest reply."""

    def test_header_and_selection(self) -> None:
        """The header and the selection line are always the first two lines."""
        data = _report({"a.py": _file(10, [3], {"f": [3]})})

        lines = format_coverage_digest(data, _SELECTION).splitlines()

        assert lines[0] == "90.0%  10 stmts  1 missed  |  1 modules measured"
        assert lines[1] == _SELECTION

    def test_ranked_by_absolute_missing(self) -> None:
        """A big module at 90% ranks above a small one at 50%."""
        big = list(range(1, 201))
        small = list(range(1, 16))
        data = _report(
            {
                "small.py": _file(30, small, {"f": small}),
                "big.py": _file(2000, big, {"g": big}),
            }
        )

        digest = format_coverage_digest(data, _SELECTION)

        assert "big.py  200 missing  (90%)" in digest
        assert "small.py  15 missing  (50%)" in digest
        assert digest.index("big.py") < digest.index("small.py")

    def test_module_level_region(self) -> None:
        """The empty-string region is rendered as <module level>."""
        data = _report({"a.py": _file(10, [1, 2], {"": [1, 2]})})

        digest = format_coverage_digest(data, _SELECTION)

        assert "<module level>  1-2" in digest

    def test_function_cap(self) -> None:
        """Only the three functions with most missing lines are shown."""
        functions = {
            "f1": [1, 3, 5, 7],
            "f2": [11, 13, 15],
            "f3": [21, 23],
            "f4": [31],
        }
        missing = sorted(line for lines in functions.values() for line in lines)
        data = _report({"a.py": _file(50, missing, functions)})

        digest = format_coverage_digest(data, _SELECTION)

        assert "f1" in digest and "f2" in digest and "f3" in digest
        assert "f4" not in digest
        assert "    … 1 more functions" in digest

    def test_no_function_marker_under_cap(self) -> None:
        """No truncation marker when every function is shown."""
        data = _report({"a.py": _file(10, [1], {"f": [1]})})

        assert "more functions" not in format_coverage_digest(data, _SELECTION)

    def test_range_cap(self) -> None:
        """The sixth range is replaced by an ellipsis."""
        lines = [1, 3, 5, 7, 9, 11]
        data = _report({"a.py": _file(20, lines, {"f": lines})})

        digest = format_coverage_digest(data, _SELECTION)

        assert "f  1, 3, 5, 7, 9, …" in digest
        assert "11" not in digest.split("f  ", 1)[1].splitlines()[0]

    def test_zero_coverage_listed_separately(self) -> None:
        """Modules with nothing covered are not ranked but listed with counts."""
        data = _report(
            {
                "a.py": _file(10, [1], {"f": [1]}),
                "probe.py": _file(150, list(range(1, 151)), {"": [1]}),
            }
        )

        digest = format_coverage_digest(data, _SELECTION)

        assert "probe.py  150 missing" not in digest
        assert "1 modules have no covered statements in this selection:" in digest
        assert "    probe.py (150 missing statements)" in digest
        for cause in ("untested", "not selected", "never traced"):
            assert cause not in digest

    def test_max_modules_cut(self) -> None:
        """Modules beyond max_modules are summarised in a tail line."""
        files = {
            f"m{i}.py": _file(10, list(range(1, i + 2)), {"f": list(range(1, i + 2))})
            for i in range(4)
        }
        digest = format_coverage_digest(_report(files), _SELECTION, max_modules=2)

        assert "m3.py" in digest and "m2.py" in digest
        assert "m1.py" not in digest and "m0.py" not in digest
        assert "2 further modules have gaps (use max_modules to see more)." in digest

    def test_max_modules_zero(self) -> None:
        """max_modules=0 drops the gap ranking but not the zero-coverage list."""
        data = _report(
            {
                "a.py": _file(10, [1], {"f": [1]}),
                "z.py": _file(5, [1, 2, 3, 4, 5], {"": [1]}),
            }
        )

        digest = format_coverage_digest(data, _SELECTION, max_modules=0)

        assert "a.py" not in digest
        assert "1 modules have no covered statements in this selection:" in digest
        assert "    z.py (5 missing statements)" in digest
        assert "… and 1 more" not in digest
        assert "1 further modules have gaps" in digest

    def test_negative_max_modules_clamped(self) -> None:
        """A negative max_modules behaves like 0."""
        data = _report({"a.py": _file(10, [1], {"f": [1]})})

        assert format_coverage_digest(
            data, _SELECTION, max_modules=-3
        ) == format_coverage_digest(data, _SELECTION, max_modules=0)

    def test_file_level_fallback(self) -> None:
        """Without functions data, file-level ranges and one note are shown."""
        data = _report(
            {
                "a.py": _file(20, [1, 2, 4]),
                "b.py": _file(20, [5, 6]),
            }
        )

        digest = format_coverage_digest(data, _SELECTION)

        assert "    1-2, 4" in digest
        assert "    5-6" in digest
        assert digest.count("coverage >= 7.6.0") == 1

    def test_fail_under_zero(self) -> None:
        """No threshold configured yields no fail_under line."""
        data = _report({"a.py": _file(10, [1], {"f": [1]})})

        assert "fail_under" not in format_coverage_digest(data, _SELECTION)

    def test_fail_under_configured(self) -> None:
        """A configured threshold is named and said not to be applied."""
        data = _report({"a.py": _file(10, [1], {"f": [1]})})

        digest = format_coverage_digest(data, _SELECTION, fail_under=80.0)

        assert "fail_under=80 is configured; not applied to this run" in digest

    def test_fail_under_unreadable(self) -> None:
        """An unreadable threshold is reported as such."""
        data = _report({"a.py": _file(10, [1], {"f": [1]})})

        digest = format_coverage_digest(data, _SELECTION, fail_under=None)

        assert "fail_under: could not be read from the coverage config" in digest

    @pytest.mark.parametrize(
        ("outcome", "expected"),
        [
            ({"failed_collectors": 47}, [_COLLECTOR_WARNING]),
            ({"failed_tests": 2}, [_TEST_WARNING]),
            (
                {"failed_collectors": 47, "failed_tests": 2},
                [_COLLECTOR_WARNING, _TEST_WARNING],
            ),
            ({"generic_warning": True}, [_GENERIC_WARNING]),
            ({}, []),
        ],
        ids=["collectors", "tests", "both", "generic", "none"],
    )
    def test_warning_lines_come_first(
        self, outcome: dict[str, Any], expected: list[str]
    ) -> None:
        """Each warning that applies leads the digest, in a fixed order."""
        data = _report({"a.py": _file(10, [1], {"f": [1]})})

        lines = format_coverage_digest(data, _SELECTION, **outcome).splitlines()

        assert lines[: len(expected)] == expected
        assert "⚠" not in "\n".join(lines[len(expected) :])

    def test_warning_lines_use_the_singular(self) -> None:
        """A count of 1 reads as one collector and one test."""
        data = _report({"a.py": _file(10, [1], {"f": [1]})})

        digest = format_coverage_digest(
            data, _SELECTION, failed_collectors=1, failed_tests=1
        )

        assert "⚠ 1 collector failed —" in digest
        assert "⚠ 1 test failed —" in digest

    def test_collection_only_digest_does_not_claim_tests_failed(self) -> None:
        """Failed collectors alone never read as failed tests."""
        data = _report({"a.py": _file(10, [1], {"f": [1]})})

        digest = format_coverage_digest(data, _SELECTION, failed_collectors=47)

        assert "tests failed" not in digest

    def test_fully_covered(self) -> None:
        """No gaps at all is said explicitly."""
        data = _report({"a.py": _file(10, [], {"f": []})})

        digest = format_coverage_digest(data, _SELECTION)

        assert "No uncovered statements in the measured modules." in digest


def _pytest_report(
    collectors: list[Collector] | None = None, **counts: int
) -> PytestReport:
    return PytestReport(
        created=0.0,
        duration=1.0,
        exitcode=0,
        root="/project",
        environment={},
        summary=Summary(collected=1, total=1, **counts),
        collectors=collectors,
    )


def _verdict(status: RunStatus) -> RunVerdict:
    return RunVerdict(status, [], 0)


class TestRunOutcome:
    """Test the failure state of one run."""

    def test_no_report_gives_zeros(self) -> None:
        """Without a report there is nothing to count, and no generic warning."""
        assert run_outcome(None, _verdict(RunStatus.ERROR)) == {
            "failed_collectors": 0,
            "failed_tests": 0,
            "generic_warning": False,
        }

    def test_failed_and_error_both_count_as_failed_tests(self) -> None:
        """The failed-test count adds summary.failed and summary.error."""
        report = _pytest_report(failed=2, error=3)

        outcome = run_outcome(report, _verdict(RunStatus.FAILED))

        assert outcome["failed_tests"] == 5

    def test_summary_error_alone_counts_as_a_failed_test(self) -> None:
        """classify_run returns FAILED on summary.error alone, so it counts."""
        outcome = run_outcome(_pytest_report(error=1), _verdict(RunStatus.FAILED))

        assert outcome["failed_tests"] == 1
        assert outcome["generic_warning"] is False

    def test_failed_collectors_are_counted(self) -> None:
        """Failed collectors count; a collected one does not."""
        report = _pytest_report(
            [
                Collector(nodeid="a", outcome="failed", result=[]),
                Collector(nodeid="b", outcome="failed", result=[]),
                Collector(nodeid="c", outcome="passed", result=[]),
            ]
        )

        outcome = run_outcome(report, _verdict(RunStatus.ERROR))

        assert outcome["failed_collectors"] == 2
        assert outcome["generic_warning"] is False

    def test_error_with_zero_counts_sets_the_generic_warning(self) -> None:
        """An ERROR run with nothing counted still has to say something."""
        outcome = run_outcome(_pytest_report(), _verdict(RunStatus.ERROR))

        assert outcome["generic_warning"] is True

    @pytest.mark.parametrize("status", [RunStatus.PASSED, RunStatus.SUSPICIOUS])
    def test_other_statuses_have_no_generic_warning(self, status: RunStatus) -> None:
        """Only ERROR sets the generic warning."""
        outcome = run_outcome(_pytest_report(), _verdict(status))

        assert outcome["generic_warning"] is False


class TestNoReportMessage:
    """Test the reply for a run with no coverage report."""

    @pytest.mark.parametrize(
        ("failed_collectors", "expected"),
        [
            (0, "Coverage report was not produced."),
            (1, "Coverage report was not produced. 1 collector failed."),
            (47, "Coverage report was not produced. 47 collectors failed."),
        ],
    )
    def test_message(self, failed_collectors: int, expected: str) -> None:
        """The failed-collector count is included when there is one."""
        assert no_report_message(failed_collectors) == expected
