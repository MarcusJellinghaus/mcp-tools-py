"""Functions for running pytest tests and processing results."""

import logging
import os
import shutil
import tempfile
from dataclasses import replace

from mcp_tools_py.code_checker_pytest.models import PytestReport
from mcp_tools_py.code_checker_pytest.parsers import parse_pytest_report
from mcp_tools_py.code_checker_pytest.pytest_config import (
    EffectiveConfig,
    effective_config,
)
from mcp_tools_py.code_checker_pytest.utils import create_error_context, read_file
from mcp_tools_py.code_checker_pytest.verdict import (
    FailureKind,
    PytestRun,
    RunFailure,
    RunStatus,
    RunVerdict,
    classify_run,
)
from mcp_tools_py.code_checker_pytest.workers import resolve_workers
from mcp_tools_py.utils.project_config import (
    pytest_config_problem,
    resolve_test_paths,
)
from mcp_tools_py.utils.subprocess_runner import (
    CommandResult,
    check_tool_missing_error,
    execute_command,
    truncate_stderr,
)


def _build_error_detail(output: str, error_output: str) -> str:
    """Build a stderr/stdout snippet string for error messages.

    Returns:
        Combined snippet with stderr/stdout sections, possibly empty.
    """
    stderr_snippet = (
        truncate_stderr(error_output.strip())
        if error_output and error_output.strip()
        else ""
    )
    stdout_snippet = (
        truncate_stderr(output.strip()) if output and output.strip() else ""
    )
    detail = ""
    if stderr_snippet:
        detail += f" stderr: {stderr_snippet}"
    if stdout_snippet:
        detail += f" stdout: {stdout_snippet}"
    return detail


logger = logging.getLogger(__name__)

# pytest's usage-error messages for a bad -m expression
MARKER_ERRORS = (
    "Unknown marker(s) in '-m' expression",
    "Wrong expression passed to '-m'",
)


def marker_error_line(stderr: str) -> str | None:
    """Find pytest's ERROR: line for a -m problem.

    Args:
        stderr: The full stderr of the pytest run.

    Returns:
        The stripped ERROR: line naming a -m problem, or None.
    """
    for raw_line in stderr.splitlines():
        line = raw_line.strip()
        if line.startswith("ERROR:") and any(m in line for m in MARKER_ERRORS):
            return line
    return None


def _read_report(path: str) -> PytestReport | None:
    """Parse the JSON report at `path`.

    Args:
        path: The pytest-json-report file.

    Returns:
        The parsed report, or None when the file is missing or unreadable.
    """
    if not os.path.isfile(path):
        return None
    try:
        return parse_pytest_report(read_file(path))
    except (OSError, ValueError, KeyError, TypeError):
        logger.warning("Could not read the pytest report file: %s", path)
        return None


def _build_command(
    project_dir: str,
    test_folder: str | None,
    python_executable: str,
    markers: list[str] | None,
    verbosity: int,
    extra_args: list[str] | None,
    report_file_arg: str,
    skip_default_test_folder: bool,
) -> list[str]:
    """Build the pytest command line.

    Args:
        project_dir: The project directory, passed as `--rootdir`.
        test_folder: The test folder relative to `project_dir`, or None to
            resolve it from the pytest config.
        python_executable: The interpreter that runs pytest.
        markers: Marker expressions, joined with " and ".
        verbosity: The pytest verbosity level (0-3).
        extra_args: Arguments appended last.
        report_file_arg: The `--json-report-file=...` argument.
        skip_default_test_folder: When True, add no test paths (the caller
            passes them in `extra_args`).

    Returns:
        The command as a list of arguments.
    """
    command = [
        python_executable,
        "-m",
        "pytest",
    ]

    # Add verbosity flags based on level
    if verbosity > 0:
        verbosity_flag = "-" + "v" * min(verbosity, 3)  # -v, -vv, or -vvv
        command.append(verbosity_flag)

    # Add markers if provided
    if markers and len(markers) > 0:
        if len(markers) == 1:
            command.extend(["-m", markers[0]])
        else:
            # Combine multiple markers with "and"
            command.extend(["-m", " and ".join(markers)])

    # Add rootdir and json-report options
    command.extend(
        [
            "--rootdir",
            project_dir,
            "--json-report",
            report_file_arg,
        ]
    )

    # Add the test folder path (unless caller provides explicit paths)
    # before extra_args, so a trailing option can't take it as a value
    if not skip_default_test_folder:
        paths, _ = resolve_test_paths(project_dir, test_folder)
        command.extend(os.path.join(project_dir, path) for path in paths)

    # Add any extra arguments
    if extra_args:
        command.extend(extra_args)

    return command


def _build_env(env_vars: dict[str, str] | None, venv_bin: str | None) -> dict[str, str]:
    """Build the additive environment of the pytest subprocess.

    prepare_env() in subprocess_runner handles the base environment
    (os.environ copy + Python isolation).

    Args:
        env_vars: Variables set for the subprocess.
        venv_bin: The bin/Scripts directory prepended to PATH, or None.

    Returns:
        `env_vars` plus `PYTEST_SUBPROCESS_DEPTH` and, with `venv_bin`, `PATH`.
    """
    env: dict[str, str] = {}
    if env_vars:
        env.update(env_vars)

    # Add subprocess depth tracking to prevent infinite recursion
    current_depth = int(os.environ.get("PYTEST_SUBPROCESS_DEPTH", "0"))
    env["PYTEST_SUBPROCESS_DEPTH"] = str(current_depth + 1)

    # Prepend the interpreter's bin/Scripts directory so tests find its
    # console scripts
    if venv_bin:
        env["PATH"] = f"{venv_bin}{os.pathsep}{os.environ.get('PATH', '')}"

    return env


def _failed(
    kind: FailureKind,
    message: str,
    detail: str,
    *,
    command: list[str],
    shown_command: str,
    project_dir: str,
    exit_code: int | None = None,
    stderr: str | None = None,
    marker_error: str | None = None,
    skip_report: PytestReport | None = None,
) -> PytestRun:
    """Build the result of a run that produced no usable report.

    Logs the error and the warning record, except for a run without tests
    (exit 5), which is not an error: callers report it.

    Args:
        kind: The failure kind.
        message: The failure message, without `detail`.
        detail: The " stderr: … stdout: …" snippet appended to the problem.
        command: The full command, logged.
        shown_command: The command as shown in the reply.
        project_dir: The project directory, logged.
        exit_code: pytest's exit code, None without one.
        stderr: pytest's full stderr.
        marker_error: pytest's ERROR: line for a bad -m expression.
        skip_report: The parsed report of an exit-5 run.

    Returns:
        A PytestRun with an ERROR verdict and `failure` set.
    """
    if kind is not FailureKind.NO_TESTS:
        command_line = " ".join(command)
        logger.error(
            "Pytest execution failed",
            extra={
                "error": message + detail,
                "error_type": kind.value,
                "project_dir": project_dir,
                "command": command_line,
            },
        )
        logger.warning(
            "Error during pytest execution: folder=%s command=%s",
            project_dir,
            command_line,
        )
    verdict = RunVerdict(
        RunStatus.ERROR, [message + detail, f"Command: {shown_command}"], 0
    )
    failure = RunFailure(kind, message, stderr or None, marker_error, skip_report)
    return PytestRun(verdict, exit_code, failure=failure)


def _interpret(
    result: CommandResult,
    command: list[str],
    shown_command: str,
    report_file: str,
    project_dir: str,
    python_executable: str,
    timeout_seconds: int,
) -> PytestRun:
    """Turn the finished pytest subprocess into a PytestRun.

    Args:
        result: The subprocess result.
        command: The full command that ran.
        shown_command: The command as shown in the reply.
        report_file: The pytest-json-report file.
        project_dir: The project directory.
        python_executable: The interpreter that ran pytest.
        timeout_seconds: The timeout the run had.

    Returns:
        The run with its report, or with the failure that prevented one.
    """
    logger.debug("Command completed with return code: %s", result.return_code)
    detail = _build_error_detail(result.stdout, result.stderr)
    stderr = result.stderr or ""
    code = result.return_code

    def failed(
        kind: FailureKind,
        message: str,
        detail: str,
        exit_code: int | None = code,
        marker_error: str | None = None,
        skip_report: PytestReport | None = None,
    ) -> PytestRun:
        return _failed(
            kind,
            message,
            detail,
            command=command,
            shown_command=shown_command,
            project_dir=project_dir,
            exit_code=exit_code,
            stderr=stderr,
            marker_error=marker_error,
            skip_report=skip_report,
        )

    # A timeout also sets execution_error, so it must be checked first.
    if result.timed_out:
        logger.warning(
            "Command timed out after %s seconds: %s",
            timeout_seconds,
            " ".join(command),
        )
        return failed(
            FailureKind.TIMEOUT,
            f"Subprocess timed out after {timeout_seconds} seconds.",
            detail,
            exit_code=None,
        )
    if result.execution_error:
        return failed(FailureKind.ERROR, result.execution_error, detail, None)

    output = result.stdout
    combined_output = f"{output}\n{stderr}"
    logger.debug(output)

    if code == 5:
        # Read now: run_tests deletes the temporary directory afterwards.
        return failed(
            FailureKind.NO_TESTS,
            "No Tests Found: Pytest did not find any tests to run.",
            detail,
            skip_report=_read_report(report_file),
        )

    error_context = create_error_context(code, combined_output) if code else None
    report_exists = os.path.isfile(report_file)
    if code in (1, 2) and not report_exists:
        error_details = (
            error_context.error_message if error_context else combined_output
        )
        logger.warning(
            "Test collection error occurred (code %s), but continuing execution: %s",
            code,
            error_details,
        )
    elif code == 3:
        # error_context is guaranteed non-None here: code != 0.
        assert error_context is not None  # noqa: S101
        logger.warning("Pytest internal error (exit 3): %s", combined_output)
        internal_lines = "\n".join(
            line
            for line in combined_output.splitlines()
            if line.startswith("INTERNALERROR>")
        )
        prefix = f"{internal_lines}\n" if internal_lines else ""
        return failed(
            FailureKind.ERROR,
            f"{prefix}Internal Error: {error_context.exit_code_meaning}.",
            detail,
        )
    elif code == 4:
        assert error_context is not None  # noqa: S101
        logger.warning("Pytest usage error (exit 4): %s", combined_output)
        return failed(
            FailureKind.ERROR,
            f"Usage Error: {error_context.exit_code_meaning}.",
            detail,
            marker_error=marker_error_line(stderr),
        )
    elif code > 5:
        assert error_context is not None  # noqa: S101
        logger.warning("Pytest plugin error (exit %s): %s", code, combined_output)
        return failed(
            FailureKind.ERROR,
            f"Plugin Error: {error_context.exit_code_meaning}.",
            detail,
        )

    if not report_exists:
        logger.warning("Pytest produced no report file: %s", combined_output)
        tool_error = check_tool_missing_error(stderr, "pytest", python_executable)
        if tool_error:
            return failed(FailureKind.ERROR, tool_error, "")
        return failed(
            FailureKind.ERROR,
            "Test execution completed but no report file was generated. "
            "Check for configuration errors in pytest.ini or pytest plugins.",
            detail,
        )

    try:
        report = parse_pytest_report(read_file(report_file))
    except Exception as e:  # noqa: BLE001  # unreadable or malformed report
        return failed(FailureKind.ERROR, str(e), "")
    report.error_context = error_context

    logger.debug(
        "Pytest execution completed successfully",
        extra={
            "passed": report.summary.passed,
            "failed": report.summary.failed,
            "errors": report.summary.error,
            "skipped": report.summary.skipped,
            "duration": report.duration,
        },
    )
    return PytestRun(classify_run(report), code, report=report)


def run_tests(
    project_dir: str,
    test_folder: str | None,
    python_executable: str,
    markers: list[str] | None = None,
    verbosity: int = 2,
    extra_args: list[str] | None = None,
    env_vars: dict[str, str] | None = None,
    venv_bin: str | None = None,
    keep_temp_files: bool = False,
    timeout_seconds: int = 300,
    skip_default_test_folder: bool = False,
) -> PytestRun:
    """Run pytest tests in the specified project directory and test folder and returns the results.

    A `ValueError` from resolving the pytest config's `testpaths` propagates;
    the temporary folder is removed either way. Any exception raised while
    running pytest or reading its report becomes an ERROR failure that keeps
    the command.

    Args:
        project_dir: The path to the project directory
        test_folder: The path to the folder containing the tests relative to the project directory, or None to resolve from the pytest config's `testpaths` (`pyproject.toml` or `pytest.toml`), then 'tests'
        python_executable: Optional path to Python interpreter to use. Defaults to sys.executable if not provided
        markers: Optional list of pytest markers to filter tests. Examples: ['slow', 'integration', 'unit']
        verbosity: Integer for pytest verbosity level (0-3). Default is 2. Higher values provide more detailed output
        extra_args: Optional list of additional pytest arguments. Examples: ['-x', '--no-header', '--durations=10']
        env_vars: Optional dictionary of environment variables to set for the subprocess. Example: {'DEBUG': '1'}
        venv_bin: Optional bin/Scripts directory to prepend to PATH. This is the directory holding the interpreter's console scripts, not a virtual environment root
        keep_temp_files: Whether to keep temporary files after execution (useful for debugging failures)
        timeout_seconds: Maximum time in seconds to wait for test execution. Default is 300 seconds
        skip_default_test_folder: When True, do not add `test_folder` to the pytest command (caller already passed test paths via `extra_args`)

    Returns:
        PytestRun: The report and its verdict, or the failure (timeout, no
        tests, error) that prevented a usable report; the notes are empty.
    """
    # Create a temporary directory for output files
    temp_dir = tempfile.mkdtemp(prefix="pytest_runner_")
    temp_report_file = os.path.join(temp_dir, "pytest_result.json")

    logger.debug(
        "Starting pytest execution",
        extra={
            "project_dir": project_dir,
            "test_folder": test_folder,
            "markers": markers,
            "verbosity": verbosity,
            "venv_bin": venv_bin,
        },
    )

    # Check for recursive pytest execution
    if os.environ.get("PYTEST_SUBPROCESS_DEPTH", "0") != "0":
        logger.warning(
            "Detected nested pytest execution",
            extra={
                "depth": os.environ.get("PYTEST_SUBPROCESS_DEPTH"),
                "project_dir": project_dir,
            },
        )
        # Log warning but continue - this might be intentional in some test scenarios

    try:
        report_file_arg = f"--json-report-file={temp_report_file}"
        command = _build_command(
            project_dir,
            test_folder,
            python_executable,
            markers,
            verbosity,
            extra_args,
            report_file_arg,
            skip_default_test_folder,
        )

        # The command as shown in error replies: without the temporary report file
        shown_command = " ".join(arg for arg in command if arg != report_file_arg)

        logger.debug("Running command: %s", " ".join(command))

        env = _build_env(env_vars, venv_bin)

        try:
            subprocess_result = execute_command(
                command=command,
                cwd=project_dir,
                timeout_seconds=timeout_seconds,
                env=env,
            )
        except Exception as e:  # noqa: BLE001  # the reply and the records keep the command
            return _failed(
                FailureKind.ERROR,
                str(e),
                "",
                command=command,
                shown_command=shown_command,
                project_dir=project_dir,
            )
        return _interpret(
            subprocess_result,
            command,
            shown_command,
            temp_report_file,
            project_dir,
            python_executable,
            timeout_seconds,
        )
    finally:
        # Clean up temporary files unless keep_temp_files is True
        if not keep_temp_files and os.path.exists(temp_dir):
            try:
                shutil.rmtree(temp_dir)
            except OSError as cleanup_error:
                logger.warning(
                    "Failed to clean up temporary directory: %s", cleanup_error
                )


def check_code_with_pytest(
    project_dir: str,
    python_executable: str,
    test_folder: str | None = None,
    markers: list[str] | None = None,
    verbosity: int = 2,
    extra_args: list[str] | None = None,
    env_vars: dict[str, str] | None = None,
    venv_bin: str | None = None,
    keep_temp_files: bool = False,
    timeout_seconds: int = 300,
    skip_default_test_folder: bool = False,
    effective: EffectiveConfig | None = None,
) -> PytestRun:
    """Run pytest on the specified project and return results.

    Args:
        project_dir: Path to the project directory
        test_folder: Path to the test folder (relative to project_dir). Overrides `testpaths`. Defaults to the pytest config's `testpaths` (`pyproject.toml` or `pytest.toml`), then 'tests'
        python_executable: Optional path to Python interpreter to use for running tests. If None, defaults to sys.executable
        markers: Optional list of pytest markers to filter tests. Examples: ['slow', 'integration', 'unit']
        verbosity: Integer for pytest verbosity level (0-3), default 2. Higher values provide more detailed output
        extra_args: Optional list of additional pytest arguments. Examples: ['-x', '--no-header']
        env_vars: Optional dictionary of environment variables for the subprocess. Example: {'DEBUG': '1', 'PYTHONPATH': '/custom/path'}
        venv_bin: Optional bin/Scripts directory to prepend to PATH. This is the directory holding the interpreter's console scripts, not a virtual environment root
        keep_temp_files: Whether to keep temporary files after test execution. Useful for debugging when tests fail
        timeout_seconds: Maximum time in seconds to wait for test execution. Default is 300 seconds
        skip_default_test_folder: When True, do not add `test_folder` to the pytest command (caller already passed test paths via `extra_args`)
        effective: The effective config of the call, when the caller already computed it; computed from `markers`, `extra_args` and `env_vars` when None

    Returns:
        The PytestRun of `run_tests`, with `test_paths_note` (`testpaths` set
        but no entry exists, or the pytest config is not read), `workers_note`
        and `workers_serial` filled in, on success and on failure. An
        unforeseen exception becomes an ERROR failure whose problems hold
        only its text.
    """
    logger.debug(
        "Starting pytest code check",
        extra={
            "project_dir": project_dir,
            "test_folder": test_folder,
            "markers": markers,
            "verbosity": verbosity,
        },
    )

    # Neither raises; the plan is needed on success and on failure.
    if effective is None:
        effective = effective_config(project_dir, markers, extra_args or [], env_vars)
    plan = resolve_workers(effective, env_vars)

    note = None
    try:
        if skip_default_test_folder or test_folder is not None:
            note = pytest_config_problem(project_dir)
        else:
            _, note = resolve_test_paths(project_dir, test_folder)
        run = run_tests(
            project_dir,
            test_folder,
            python_executable,
            markers,
            verbosity,
            extra_args,
            plan.env,
            venv_bin,
            keep_temp_files,
            timeout_seconds,
            skip_default_test_folder=skip_default_test_folder,
        )
    except Exception as e:  # noqa: BLE001  # unforeseen only; expected failures are values
        run = PytestRun(
            RunVerdict(RunStatus.ERROR, [str(e)], 0),
            None,
            failure=RunFailure(FailureKind.ERROR, str(e)),
        )

    if run.failure is not None and run.failure.kind is not FailureKind.NO_TESTS:
        logger.error(
            "Pytest code check failed",
            extra={
                "error": run.verdict.problems[0],
                "error_type": run.failure.kind.value,
                "project_dir": project_dir,
                "test_folder": test_folder,
            },
        )
    elif run.report is not None:
        summary = run.report.summary
        logger.debug(
            "Pytest code check completed",
            extra={
                "passed": summary.passed,
                "failed": summary.failed,
                "errors": summary.error,
                "skipped": summary.skipped,
            },
        )
    return replace(
        run,
        test_paths_note=note,
        workers_note=plan.note,
        workers_serial=plan.serial,
    )
