"""Tests for timeouts and error summaries of PythonToolkit's `test` action."""

from pathlib import Path
from unittest.mock import patch

import pytest
from mcp_coder_utils.toolkit import ActionRequest, ActionResult

from mcp_tools_py.code_checker_pytest.coverage_store import start_coverage_run
from mcp_tools_py.code_checker_pytest.verdict import (
    PROBLEMS_HINT,
    XDIST_HINT,
    FailureKind,
    PytestRun,
    RunFailure,
    RunStatus,
)
from mcp_tools_py.toolkit import PythonToolkit
from tests._pytest_results import make_pytest_results
from tests.conftest import make_environment_info
from tests.test_toolkit_test import (
    _GET_ENVIRONMENT_INFO,
    _REGISTERED_MARKERS,
    _UNATTENDED_PYTEST,
    _error_results,
    _passed_results,
    _run_with,
    _write_coverage_project,
)


def _pytest_timeout(tmp_path: Path, depth: str) -> int:
    request = ActionRequest(action="test", depth=depth, project_dir=tmp_path, params={})
    target = (
        _UNATTENDED_PYTEST
        if depth == "unattended"
        else "mcp_tools_py.toolkit.check_code_with_pytest"
    )
    with (
        patch(_REGISTERED_MARKERS, return_value=[]),
        patch(target, return_value=_passed_results()) as mock_pytest,
    ):
        result = PythonToolkit().run(request)
    assert result.status == "ok"
    timeout: int = mock_pytest.call_args.kwargs["timeout_seconds"]
    return timeout


class TestRunTestTimeout:
    """Non-quick depths default pytest to the long timeout."""

    @pytest.mark.parametrize("depth", ["standard", "unattended"])
    def test_non_quick_depth_uses_long_timeout(
        self, tmp_path: Path, depth: str
    ) -> None:
        assert _pytest_timeout(tmp_path, depth) == 1800

    def test_quick_uses_default_timeout(self, tmp_path: Path) -> None:
        assert _pytest_timeout(tmp_path, "quick") == 300

    def test_pytest_timeout_setting_wins(self, tmp_path: Path) -> None:
        (tmp_path / "pyproject.toml").write_text(
            "[tool.mcp-tools-py]\npytest-timeout = 42\n"
        )

        assert _pytest_timeout(tmp_path, "standard") == 42

    def test_check_timeout_setting_wins(self, tmp_path: Path) -> None:
        (tmp_path / "pyproject.toml").write_text(
            "[tool.mcp-tools-py]\ncheck-timeout = 77\n"
        )

        assert _pytest_timeout(tmp_path, "standard") == 77

    def test_full_uses_long_timeout_for_pytest_and_coverage_run(
        self, tmp_path: Path
    ) -> None:
        pytest.importorskip("pytest_cov")
        _write_coverage_project(tmp_path)
        request = ActionRequest(
            action="test", depth="full", project_dir=tmp_path, params={}
        )

        with (
            patch(
                "mcp_tools_py.toolkit.check_code_with_pytest",
                return_value=_passed_results(),
            ) as mock_pytest,
            patch(
                "mcp_tools_py.toolkit.start_coverage_run", wraps=start_coverage_run
            ) as mock_start,
            patch("mcp_tools_py.toolkit.finish_coverage_run", return_value=None),
        ):
            result = PythonToolkit().run(request)

        assert result.status == "ok"
        assert mock_pytest.call_args.kwargs["timeout_seconds"] == 1800
        assert mock_start.call_args.args[-1] == 1800


_COMMAND = "Command: python -m pytest"


def _timeout_results() -> PytestRun:
    message = "Subprocess timed out after 300 seconds."
    return make_pytest_results(
        RunStatus.ERROR,
        [message, _COMMAND],
        failure=RunFailure(FailureKind.TIMEOUT, message),
    )


def _run_depth(tmp_path: Path, depth: str, results: PytestRun) -> ActionResult:
    request = ActionRequest(action="test", depth=depth, project_dir=tmp_path, params={})
    with (
        patch(_REGISTERED_MARKERS, return_value=[]),
        patch("mcp_tools_py.toolkit.check_code_with_pytest", return_value=results),
        patch("mcp_tools_py.toolkit.finish_coverage_run", return_value=None),
    ):
        return PythonToolkit().run(request)


def _assert_one_line(result: ActionResult) -> None:
    assert "\n" not in result.summary
    for advice in (_COMMAND, XDIST_HINT, PROBLEMS_HINT, "Pass coverage_source"):
        assert advice not in result.summary


class TestRunTestErrorSummaries:
    """`error` and `skipped` summaries are one line naming pytest; details in raw."""

    def test_quick_timeout_names_pytest_default(self, tmp_path: Path) -> None:
        result = _run_depth(tmp_path, "quick", _timeout_results())

        assert result.status == "error"
        assert result.summary == "pytest timed out after 300 s (pytest default 300 s)"
        _assert_one_line(result)
        assert _COMMAND in result.raw

    def test_standard_timeout_names_test_default(self, tmp_path: Path) -> None:
        result = _run_depth(tmp_path, "standard", _timeout_results())

        assert result.status == "error"
        assert result.summary == "pytest timed out after 1800 s (test default 1800 s)"
        _assert_one_line(result)
        assert _COMMAND in result.raw

    def test_full_timeout_names_test_default(self, tmp_path: Path) -> None:
        pytest.importorskip("pytest_cov")
        _write_coverage_project(tmp_path)

        result = _run_depth(tmp_path, "full", _timeout_results())

        assert result.status == "error"
        assert result.summary == "pytest timed out after 1800 s (test default 1800 s)"
        _assert_one_line(result)
        assert _COMMAND in result.raw

    def test_timeout_names_pytest_timeout_setting(self, tmp_path: Path) -> None:
        (tmp_path / "pyproject.toml").write_text(
            "[tool.mcp-tools-py]\npytest-timeout = 42\n"
        )

        result = _run_depth(tmp_path, "standard", _timeout_results())

        assert result.summary == (
            "pytest timed out after 42 s (pytest-timeout = 42 in pyproject.toml"
            " [tool.mcp-tools-py]; test default 1800 s)"
        )
        _assert_one_line(result)

    def test_skipped_is_one_line_with_details_in_raw(self, tmp_path: Path) -> None:
        message = "No Tests Found: Pytest did not find any tests to run."
        problem = f"{message}\nstdout:\ncollected 0 items"
        results = make_pytest_results(
            RunStatus.ERROR,
            [problem, _COMMAND],
            failure=RunFailure(FailureKind.NO_TESTS, message),
        )

        result = _run_depth(tmp_path, "standard", results)

        assert result.status == "skipped"
        assert result.summary.startswith("pytest: No Tests Found")
        _assert_one_line(result)
        assert _COMMAND in result.raw
        assert "collected 0 items" in result.raw

    def test_exception_error_names_last_stderr_line(self, tmp_path: Path) -> None:
        message = "Usage Error: pytest rejected the arguments"
        results = make_pytest_results(
            RunStatus.ERROR,
            [f"{message}\nstderr: ...", _COMMAND],
            failure=RunFailure(
                FailureKind.ERROR,
                message,
                stderr="usage: pytest\nERROR: Unknown marker\n",
            ),
        )

        result = _run_depth(tmp_path, "standard", results)

        assert result.status == "error"
        assert result.summary == f"pytest: {message} - ERROR: Unknown marker"
        _assert_one_line(result)
        assert _COMMAND in result.raw

    def test_xdist_problem_keeps_hint_out_of_summary(self, tmp_path: Path) -> None:
        results = _error_results(
            3,
            "INTERNALERROR> boom",
            [],
            problem="Different tests were collected between gw0 and gw1.",
        )

        result = _run_with(tmp_path, results)

        assert result.status == "error"
        assert result.summary.startswith("pytest: exit code 3 (Internal pytest error)")
        _assert_one_line(result)
        assert XDIST_HINT in result.raw

    def test_no_tests_found_text_in_failure_without_report_is_error(
        self, tmp_path: Path
    ) -> None:
        message = "Usage Error: No Tests Found in conftest.py output"
        results = make_pytest_results(
            RunStatus.ERROR,
            [message, _COMMAND],
            failure=RunFailure(FailureKind.ERROR, message),
            exit_code=4,
        )

        result = _run_depth(tmp_path, "standard", results)

        assert result.status == "error"
        assert result.summary.startswith(f"pytest: {message}")

    def test_no_tests_found_text_in_report_error_is_error(self, tmp_path: Path) -> None:
        results = _error_results(
            2, "KeyboardInterrupt", [], problem="pytest.exit: No Tests Found"
        )

        result = _run_with(tmp_path, results)

        assert result.status == "error"
        assert result.summary.startswith("pytest: exit code 2")

    def test_full_coverage_source_error_is_one_line(self, tmp_path: Path) -> None:
        (tmp_path / "tests").mkdir()
        (tmp_path / "pyproject.toml").write_text(
            '[tool.setuptools.packages.find]\nwhere = ["tests"]\n\n'
            '[tool.pytest.ini_options]\ntestpaths = ["tests"]\n'
        )
        info = make_environment_info(
            distributions={"pytest-json-report": "1.5.0", "pytest-cov": "5.0.0"}
        )

        with patch(_GET_ENVIRONMENT_INFO, return_value=info):
            result = _run_depth(tmp_path, "full", _passed_results())

        assert result.status == "error"
        assert result.summary.startswith("pytest: Error resolving coverage source")
        _assert_one_line(result)
