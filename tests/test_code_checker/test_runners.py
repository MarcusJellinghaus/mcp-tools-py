"""
Tests for the code_checker_pytest runner functionality.
"""

import json
import logging
import os
import sys
import tempfile
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_tools_py.code_checker_pytest import (
    PytestReport,
    check_code_with_pytest,
    run_tests,
)
from mcp_tools_py.code_checker_pytest.reporting import get_test_summary
from mcp_tools_py.code_checker_pytest.verdict import (
    FailureKind,
    PytestRun,
    RunFailure,
    RunStatus,
    RunVerdict,
    classify_run,
)
from tests.conftest import make_command_result

from .test_code_checker_pytest_common import _cleanup_test_project, _create_test_project


def _failure(run: PytestRun) -> RunFailure:
    """The failure of `run`, which must have one."""
    assert run.failure is not None
    return run.failure


def _passed_run(report: PytestReport) -> PytestRun:
    """The run_tests result of a run that produced `report`."""
    return PytestRun(classify_run(report), 0, report=report)


def test_run_tests() -> None:
    """Integration test for run_tests function with a sample project."""
    with tempfile.TemporaryDirectory() as tmpdir:
        test_dir = Path(tmpdir)
        _create_test_project(test_dir)

        try:
            # Run the tests and parse the report
            run = run_tests(str(test_dir), "tests", python_executable=sys.executable)
            assert run.failure is None
            result = run.report
            assert isinstance(result, PytestReport)

            # Check the summary
            assert result.summary.total == 2
            assert result.summary.passed == 1
            assert result.summary.failed == 1
            assert result.summary.collected == 2

            # Make sure tests are not None before accessing
            assert result.tests is not None

            # Find the passing and failing tests
            passing_test = next(
                (t for t in result.tests if t.nodeid.endswith("::test_passing")), None
            )
            failing_test = next(
                (t for t in result.tests if t.nodeid.endswith("::test_failing")), None
            )

            # Assert the passing test
            assert passing_test is not None
            assert passing_test.outcome == "passed"
            assert passing_test.call is not None
            assert passing_test.call.outcome == "passed"

            # Assert the failing test
            assert failing_test is not None
            assert failing_test.outcome == "failed"
            assert failing_test.call is not None
            assert failing_test.call.outcome == "failed"
            assert failing_test.call.crash is not None
            assert "assert 1 == 2" in failing_test.call.crash.message
        finally:
            _cleanup_test_project(test_dir)


def test_run_tests_with_custom_parameters() -> None:
    """Test run_tests function with custom parameters."""
    with tempfile.TemporaryDirectory() as tmpdir:
        test_dir = Path(tmpdir)
        _create_test_project(test_dir)

        # Create a test with a custom marker
        with open(test_dir / "tests" / "test_marked.py", "w", encoding="utf-8") as f:
            f.write("""
import pytest

@pytest.mark.slow
def test_slow():
    assert True
""")

        try:
            # Run tests with markers filter
            run = run_tests(
                str(test_dir),
                "tests",
                python_executable=sys.executable,
                markers=["slow"],
                verbosity=3,
                keep_temp_files=True,
            )

            assert run.failure is None
            result = run.report
            assert isinstance(result, PytestReport)

            # Only the marked test should be run
            assert result.summary.total == 1
            assert result.summary.deselected == 2
            assert result.summary.total == 1
            assert result.summary.passed == 1

        finally:
            _cleanup_test_project(test_dir)


def test_run_tests_no_tests_found() -> None:
    """Test the run_tests function when no tests are found."""
    with tempfile.TemporaryDirectory() as tmpdir:
        test_dir = Path(tmpdir)
        (test_dir / "src").mkdir(parents=True, exist_ok=True)
        (test_dir / "tests").mkdir(parents=True, exist_ok=True)

        with open(test_dir / "src" / "__init__.py", "w", encoding="utf-8") as f:
            f.write("")
        with open(test_dir / "tests" / "__init__.py", "w", encoding="utf-8") as f:
            f.write("")

        try:
            run = run_tests(str(test_dir), "tests", python_executable=sys.executable)
            failure = _failure(run)
            assert failure.kind is FailureKind.NO_TESTS
            assert failure.message == (
                "No Tests Found: Pytest did not find any tests to run."
            )
        finally:
            _cleanup_test_project(test_dir)


@patch("mcp_tools_py.code_checker_pytest.runners.execute_command")
def test_run_tests_prepends_venv_bin_verbatim(mock_execute: MagicMock) -> None:
    """venv_bin lands at the front of PATH as given, with no Scripts/bin appended."""
    mock_execute.return_value = make_command_result(
        return_code=1, execution_error="stopped before parsing"
    )

    run = run_tests(
        "/test/project",
        "tests",
        python_executable=sys.executable,
        venv_bin="/some/bin",
    )

    assert _failure(run).kind is FailureKind.ERROR
    env = mock_execute.call_args.kwargs["env"]
    assert env["PATH"] == f"/some/bin{os.pathsep}{os.environ.get('PATH', '')}"


@patch("mcp_tools_py.code_checker_pytest.runners.run_tests")
def test_check_code_with_pytest(mock_run_tests: MagicMock) -> None:
    """Test the full check_code_with_pytest function."""
    # Create a mock Summary instance for our mock report
    mock_summary = MagicMock()
    mock_summary.collected = 2
    mock_summary.total = 2
    mock_summary.passed = 2
    mock_summary.failed = 0
    mock_summary.error = 0
    mock_summary.skipped = 0
    mock_summary.xfailed = 0
    mock_summary.xpassed = 0
    mock_summary.deselected = 0

    # Mock the run_tests function to return a test report
    mock_report = PytestReport(
        created=1678972345.123,
        duration=0.5,
        exitcode=0,
        root="/path/to/project",
        environment={"Python": "3.9.0"},
        summary=mock_summary,
    )
    mock_run_tests.return_value = _passed_run(mock_report)

    # Call the function
    result = check_code_with_pytest("/test/project", python_executable=sys.executable)

    # Verify the results
    assert result.verdict.status is RunStatus.PASSED
    assert result.failure is None
    assert result.report is mock_report
    assert result.report.summary.collected == 2
    assert result.report.summary.passed == 2
    assert result.report.summary.failed == 0


@patch("mcp_tools_py.code_checker_pytest.runners.run_tests")
def test_check_code_with_pytest_with_custom_parameters(
    mock_run_tests: MagicMock,
) -> None:
    """Test check_code_with_pytest with custom parameters."""
    # Create a mock Summary with all necessary attributes
    mock_summary = MagicMock()
    mock_summary.collected = 1
    mock_summary.total = 1
    mock_summary.passed = 1
    mock_summary.failed = 0
    mock_summary.error = 0
    mock_summary.skipped = 0
    mock_summary.xfailed = 0
    mock_summary.xpassed = 0
    mock_summary.deselected = 0

    # Mock the run_tests function
    mock_report = PytestReport(
        created=1678972345.123,
        duration=0.5,
        exitcode=0,
        root="/path/to/project",
        environment={"Python": "3.9.0"},
        summary=mock_summary,
    )
    mock_run_tests.return_value = mock_report

    # Set up mock report properties for a success result
    mock_report.error_context = None
    mock_report.tests = []
    mock_run_tests.return_value = _passed_run(mock_report)

    # Custom parameters to test
    custom_env = {"PYTHONPATH": "/custom/path"}
    extra_args = ["--no-header"]

    # Call the function with custom parameters
    result = check_code_with_pytest(
        project_dir="/test/project",
        python_executable=sys.executable,
        test_folder="custom_tests",
        markers=["slow"],
        verbosity=3,
        extra_args=extra_args,
        env_vars=custom_env,
        keep_temp_files=True,
    )

    # Verify run_tests was called with the correct parameters
    mock_run_tests.assert_called_once_with(
        "/test/project",
        "custom_tests",
        sys.executable,  # python_executable
        ["slow"],  # markers
        3,  # verbosity
        extra_args,
        custom_env,
        None,  # venv_bin
        True,  # keep_temp_files
        300,  # timeout_seconds (default value)
        skip_default_test_folder=False,
    )

    # Verify result is correct
    assert result.verdict.status is RunStatus.PASSED


@patch("mcp_tools_py.code_checker_pytest.runners.run_tests")
def test_check_code_with_pytest_with_failed_tests(mock_run_tests: MagicMock) -> None:
    """Test check_code_with_pytest with failed tests."""
    # Create a mock Summary instance for our mock report
    mock_summary = MagicMock()
    mock_summary.collected = 4
    mock_summary.total = 4
    mock_summary.passed = 2
    mock_summary.failed = 2
    mock_summary.error = 0
    mock_summary.skipped = 0
    mock_summary.xfailed = 0
    mock_summary.xpassed = 0
    mock_summary.deselected = 0

    # Create a mock test stage with failed outcome
    mock_call = MagicMock()
    mock_call.outcome = "failed"
    mock_call.crash = MagicMock()
    mock_call.crash.message = "AssertionError: assert 1 == 2"
    mock_call.traceback = [MagicMock()]
    mock_call.stdout = "Test output"
    mock_call.stderr = "Test error"
    mock_call.longrepr = "Failure representation"

    # Create mock tests
    mock_test = MagicMock()
    mock_test.nodeid = "test_file.py::test_failing"
    mock_test.outcome = "failed"
    mock_test.call = mock_call

    # Set up the mock report
    mock_report = PytestReport(
        created=1678972345.123,
        duration=0.5,
        exitcode=1,
        root="/path/to/project",
        environment={"Python": "3.9.0"},
        summary=mock_summary,
        tests=[mock_test],
    )
    mock_run_tests.return_value = PytestRun(
        classify_run(mock_report), 1, report=mock_report
    )

    # Call the function
    result = check_code_with_pytest("/test/project", python_executable=sys.executable)

    # Verify the results
    assert result.verdict.status is RunStatus.FAILED
    assert result.failure is None
    assert result.report is mock_report
    assert result.report.summary.collected == 4
    assert result.report.summary.passed == 2
    assert result.report.summary.failed == 2
    assert get_test_summary(result.report) == (
        "Collected 4 tests in 0.50 seconds | ✅ Passed: 2 | ❌ Failed: 2"
    )


@patch("mcp_tools_py.code_checker_pytest.runners.run_tests")
def test_check_code_with_pytest_with_error(mock_run_tests: MagicMock) -> None:
    """Test check_code_with_pytest with an error during test execution."""
    # Make run_tests raise an exception
    mock_run_tests.side_effect = Exception("Test execution error")

    # Call the function
    result = check_code_with_pytest("/test/project", python_executable=sys.executable)

    # Verify the results
    assert result == PytestRun(
        RunVerdict(RunStatus.ERROR, ["Test execution error"], 0),
        None,
        failure=RunFailure(FailureKind.ERROR, "Test execution error"),
    )


@patch("mcp_tools_py.code_checker_pytest.runners.execute_command")
def test_run_tests_skip_default_test_folder(mock_execute: MagicMock) -> None:
    """When skip_default_test_folder=True, test_folder is NOT in the command."""
    mock_result = MagicMock()
    mock_result.return_code = 5
    mock_result.stdout = "collected 0 items"
    mock_result.stderr = ""
    mock_result.execution_error = None
    mock_result.timed_out = False
    mock_execute.return_value = mock_result

    run = run_tests(
        "/test/project",
        "tests",
        python_executable=sys.executable,
        skip_default_test_folder=True,
    )

    assert _failure(run).kind is FailureKind.NO_TESTS
    # Verify the command does NOT contain the default test folder path
    called_command = mock_execute.call_args[1].get(
        "command", mock_execute.call_args[0][0] if mock_execute.call_args[0] else []
    )
    test_folder_path = os.path.join("/test/project", "tests")
    assert test_folder_path not in called_command


@patch("mcp_tools_py.code_checker_pytest.runners.execute_command")
def test_run_tests_default_test_folder_appended(mock_execute: MagicMock) -> None:
    """Default behavior: test_folder IS appended to the command."""
    mock_result = MagicMock()
    mock_result.return_code = 5
    mock_result.stdout = "collected 0 items"
    mock_result.stderr = ""
    mock_result.execution_error = None
    mock_result.timed_out = False
    mock_execute.return_value = mock_result

    run = run_tests(
        "/test/project",
        "tests",
        python_executable=sys.executable,
    )

    assert _failure(run).kind is FailureKind.NO_TESTS
    # Verify the command DOES contain the default test folder path
    called_command = mock_execute.call_args[1].get(
        "command", mock_execute.call_args[0][0] if mock_execute.call_args[0] else []
    )
    test_folder_path = os.path.join("/test/project", "tests")
    assert test_folder_path in called_command


@patch("mcp_tools_py.code_checker_pytest.runners.execute_command")
def test_run_tests_default_test_folder_before_extra_args(
    mock_execute: MagicMock,
) -> None:
    """The default test folder comes before extra_args, so no option takes it."""
    mock_result = MagicMock()
    mock_result.return_code = 5
    mock_result.stdout = "collected 0 items"
    mock_result.stderr = ""
    mock_result.execution_error = None
    mock_result.timed_out = False
    mock_execute.return_value = mock_result

    run = run_tests(
        "/test/project",
        "tests",
        python_executable=sys.executable,
        extra_args=["--cov"],
    )

    assert _failure(run).kind is FailureKind.NO_TESTS
    called_command = mock_execute.call_args[1].get(
        "command", mock_execute.call_args[0][0] if mock_execute.call_args[0] else []
    )
    test_folder_path = os.path.join("/test/project", "tests")
    assert called_command.index(test_folder_path) < called_command.index("--cov")


@pytest.mark.parametrize(
    "case_id, returncode, execution_error, timed_out, report_exists, "
    "label, kind, log_substring",
    [
        (
            "execution_error",
            0,
            "subprocess crashed: signal 9",
            False,
            True,
            "subprocess crashed",
            FailureKind.ERROR,
            None,
        ),
        (
            "subprocess_timeout",
            0,
            "Process timed out after 300 seconds",
            True,
            True,
            "Subprocess timed out after 300 seconds",
            FailureKind.TIMEOUT,
            "command timed out after",
        ),
        (
            "internal_error_3",
            3,
            None,
            False,
            True,
            "Internal Error",
            FailureKind.ERROR,
            "internal error (exit 3)",
        ),
        (
            "usage_error_4",
            4,
            None,
            False,
            True,
            "Usage Error",
            FailureKind.ERROR,
            "usage error (exit 4)",
        ),
        (
            "plugin_error_6",
            6,
            None,
            False,
            True,
            "Plugin Error",
            FailureKind.ERROR,
            "plugin error (exit 6)",
        ),
        (
            "no_report_file",
            0,
            None,
            False,
            False,
            "no report file was generated",
            FailureKind.ERROR,
            "produced no report file",
        ),
    ],
)
@patch("mcp_tools_py.code_checker_pytest.runners.execute_command")
def test_run_tests_surfaces_pytest_output_on_error_exit_codes(
    mock_execute: MagicMock,
    caplog: pytest.LogCaptureFixture,
    case_id: str,
    returncode: int,
    execution_error: str | None,
    timed_out: bool,
    report_exists: bool,
    label: str,
    kind: FailureKind,
    log_substring: str | None,
) -> None:
    """All early / exit-code / no-report-file failures must include pytest
    stdout/stderr in the first problem AND emit a matching WARNING log
    record where applicable (no print to stdout)."""
    mock_result = MagicMock(
        return_code=returncode,
        stdout="STDOUT_MARKER_xyz",
        stderr="STDERR_MARKER_abc",
        execution_error=execution_error,
        timed_out=timed_out,
    )
    mock_execute.return_value = mock_result

    with (
        caplog.at_level(
            logging.WARNING, logger="mcp_tools_py.code_checker_pytest.runners"
        ),
        patch(
            "mcp_tools_py.code_checker_pytest.runners.os.path.isfile",
            return_value=report_exists,
        ),
    ):
        run = run_tests("/test/project", "tests", python_executable=sys.executable)

    failure = _failure(run)
    assert failure.kind is kind, case_id
    assert label in failure.message, case_id
    msg = run.verdict.problems[0]
    assert label in msg, f"case {case_id}: expected label {label!r} in {msg!r}"
    assert "STDERR_MARKER_abc" in msg, (
        f"case {case_id}: expected STDERR marker in {msg!r}"
    )
    assert "STDOUT_MARKER_xyz" in msg, (
        f"case {case_id}: expected STDOUT marker in {msg!r}"
    )

    if log_substring is not None:
        matching = [
            r
            for r in caplog.records
            if r.levelno == logging.WARNING and log_substring in r.getMessage().lower()
        ]
        assert matching, f"expected WARNING for case {case_id}"


@patch("mcp_tools_py.code_checker_pytest.runners.execute_command")
def test_internal_error_3_preserves_internalerror_block_untruncated(
    mock_execute: MagicMock,
) -> None:
    """Exit-3: INTERNALERROR> lines must survive the 500-char truncate_stderr cap."""
    noise = "X" * 600
    internalerror_block = "\n".join(
        [
            "INTERNALERROR> Traceback (most recent call last):",
            'INTERNALERROR>   File ".../xdist/dsession.py", line 217, in worker_workerfinished',
            "INTERNALERROR>     assert not crashitem, (crashitem, node)",
            "INTERNALERROR> AssertionError: ('tests/workflows/.../test_workflow.py::TestX::test_y', <WorkerController gw4>)",
        ]
    )
    stderr_payload = f"{noise}\n{internalerror_block}\n{noise}"

    mock_execute.return_value = MagicMock(
        return_code=3,
        stdout="",
        stderr=stderr_payload,
        execution_error=None,
        timed_out=False,
    )

    with patch(
        "mcp_tools_py.code_checker_pytest.runners.os.path.isfile",
        return_value=True,
    ):
        run = run_tests("/test/project", "tests", python_executable=sys.executable)

    msg = _failure(run).message
    for line in internalerror_block.splitlines():
        assert line in msg, f"missing INTERNALERROR line: {line!r}"
    assert "Internal Error" in msg


@patch("mcp_tools_py.code_checker_pytest.runners.execute_command")
def test_run_tests_never_installs_packages(mock_execute: MagicMock) -> None:
    """A missing pytest-json-report is an error; run_tests never runs pip."""
    mock_execute.return_value = MagicMock(
        return_code=1,
        stdout="",
        stderr="No module named 'pytest_json_report'",
        execution_error=None,
        timed_out=False,
    )

    with patch(
        "mcp_tools_py.code_checker_pytest.runners.os.path.isfile",
        return_value=False,
    ):
        run = run_tests("/test/project", "tests", python_executable=sys.executable)

    assert _failure(run).kind is FailureKind.ERROR
    assert mock_execute.call_count == 1
    for call in mock_execute.call_args_list:
        assert "pip" not in call.kwargs["command"]


@patch("mcp_tools_py.code_checker_pytest.runners.execute_command")
def test_path_args_skip_default_folder_integration(mock_execute: MagicMock) -> None:
    """Integration: skip_default_test_folder=True keeps user path, omits default."""
    mock_result = MagicMock()
    mock_result.return_code = 5
    mock_result.stdout = "collected 0 items"
    mock_result.stderr = ""
    mock_result.execution_error = None
    mock_result.timed_out = False
    mock_execute.return_value = mock_result

    user_path = "tests/test_specific.py::test_func"

    result = check_code_with_pytest(
        project_dir="/test/project",
        python_executable=sys.executable,
        extra_args=[user_path],
        skip_default_test_folder=True,
    )

    verdict = result.verdict
    assert verdict.status is RunStatus.ERROR
    assert "No Tests Found" in verdict.problems[0]

    called_command = mock_execute.call_args[1].get(
        "command", mock_execute.call_args[0][0] if mock_execute.call_args[0] else []
    )
    # User path should be in command
    assert user_path in called_command
    # Default test folder should NOT be in command
    test_folder_path = os.path.join("/test/project", "tests")
    assert test_folder_path not in called_command


_RUNNERS = "mcp_tools_py.code_checker_pytest.runners"


@pytest.mark.parametrize(
    "case_id, mock_kwargs, unparsable_report, expected",
    [
        (
            "no_tests",
            {"return_code": 5, "stdout": "collected 0 items"},
            False,
            "No Tests Found",
        ),
        (
            "timeout",
            {
                "timed_out": True,
                "execution_error": "Process timed out after 300 seconds",
            },
            False,
            "Subprocess timed out after 300 seconds",
        ),
        ("unparsable_report", {"return_code": 0}, True, "x"),
    ],
)
@patch(f"{_RUNNERS}.execute_command")
def test_check_code_with_pytest_error_reply_names_command(
    mock_execute: MagicMock,
    case_id: str,
    mock_kwargs: dict[str, object],
    unparsable_report: bool,
    expected: str,
) -> None:
    """A failure after the command is built adds one Command: line to the reply."""
    result_kwargs: dict[str, object] = {
        "return_code": 0,
        "stdout": "",
        "stderr": "",
        "execution_error": None,
        "timed_out": False,
    }
    result_kwargs.update(mock_kwargs)
    mock_execute.return_value = MagicMock(**result_kwargs)

    with ExitStack() as stack:
        if unparsable_report:
            stack.enter_context(patch(f"{_RUNNERS}.os.path.isfile", return_value=True))
            stack.enter_context(patch(f"{_RUNNERS}.read_file", return_value="{}"))
            stack.enter_context(
                patch(
                    f"{_RUNNERS}.parse_pytest_report",
                    side_effect=json.JSONDecodeError("x", "", 0),
                )
            )
        result = check_code_with_pytest(
            project_dir="/test/project",
            python_executable=sys.executable,
            extra_args=["tests"],
            skip_default_test_folder=True,
        )

    verdict = result.verdict
    assert verdict.status is RunStatus.ERROR
    assert expected in verdict.problems[0], case_id
    command_lines = [
        line
        for problem in verdict.problems
        for line in problem.splitlines()
        if line.startswith("Command: ")
    ]
    assert len(command_lines) == 1, case_id
    assert "-m pytest" in command_lines[0]
    assert "--json-report" in command_lines[0]
    assert "--json-report-file" not in command_lines[0]
    if case_id == "timeout":
        assert "-m pytest" not in verdict.problems[0]
