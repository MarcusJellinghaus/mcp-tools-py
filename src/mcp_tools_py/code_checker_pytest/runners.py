"""Functions for running pytest tests and processing results."""

import logging
import os
import shutil
import tempfile
from typing import Any

from mcp_tools_py.code_checker_pytest.models import PytestReport
from mcp_tools_py.code_checker_pytest.parsers import parse_pytest_report
from mcp_tools_py.code_checker_pytest.pytest_config import (
    EffectiveConfig,
    effective_config,
)
from mcp_tools_py.code_checker_pytest.reporting import get_test_summary
from mcp_tools_py.code_checker_pytest.utils import create_error_context, read_file
from mcp_tools_py.code_checker_pytest.verdict import (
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

# Attributes run_tests sets on an exception it re-raises: the command, for the
# error reply; pytest's exit code; pytest's ERROR: line for a -m problem; the
# parsed report of an exit-5 run, for its skip block; the " stderr: … stdout: …"
# detail appended to the message, so callers can strip it; the full stderr.
_COMMAND_ATTR = "pytest_command"
_EXIT_CODE_ATTR = "pytest_exit_code"
_MARKER_ERROR_ATTR = "pytest_marker_error"
_SKIP_REPORT_ATTR = "pytest_skip_report"
_DETAIL_ATTR = "pytest_detail"
_STDERR_ATTR = "pytest_stderr"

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


class ProcessResult:
    """Adapter class that mimics subprocess.CompletedProcess interface.

    This class serves as a bridge between our custom CommandResult from
    subprocess_runner and the standard subprocess.CompletedProcess interface
    that the rest of the pytest runner code expects.

    Why this is needed:
    - The subprocess_runner module returns CommandResult objects with enhanced
      functionality (timeout handling, STDIO isolation for Python commands, etc.)
    - The pytest parsing and reporting code expects objects with the
      subprocess.CompletedProcess interface (returncode, stdout, stderr attributes)
    - This adapter allows us to use the enhanced subprocess_runner while maintaining
      compatibility with existing code that expects the standard interface

    Attributes:
        returncode: The exit code of the process (0 indicates success)
        stdout: The captured standard output as a string
        stderr: The captured standard error as a string

    Note:
        This class is internal to the pytest runner module and should not be
        used elsewhere. If other modules need similar functionality, consider
        creating a shared adapter in the utils package.
    """

    def __init__(self, returncode: int, stdout: str, stderr: str) -> None:
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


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
) -> PytestReport:
    """Run pytest tests in the specified project directory and test folder and returns the results.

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
        PytestReport: An object containing the results of the test session with the following attributes:
        - summary: Summary statistics of the test run (passed, failed, skipped counts)
        - test_results: List of individual test results with detailed information
        - error_context: Information about any errors that occurred during execution

    Raises:
        RuntimeError: For pytest internal errors, plugin errors, or missing pytest.
        TimeoutError: If pytest execution exceeds `timeout_seconds`.
        ValueError: For pytest usage errors or when no tests are collected.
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
        # If you want to prevent it entirely, raise an exception here:
        # raise RuntimeError("Recursive pytest execution detected! This usually indicates a test configuration problem.")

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

        exit_code: int | None = None
        marker_error: str | None = None
        detail = stderr_text = ""
        try:
            # Execute the subprocess using subprocess_runner
            subprocess_result = execute_command(
                command=command,
                cwd=project_dir,
                timeout_seconds=timeout_seconds,  # Use configurable timeout
                env=env,
            )

            logger.debug(
                "Command completed with return code: %s",
                subprocess_result.return_code,
            )
            detail = _build_error_detail(
                subprocess_result.stdout, subprocess_result.stderr
            )
            stderr_text = subprocess_result.stderr or ""

            # Handle subprocess execution errors — a timeout also sets
            # execution_error, so it must be checked first.
            if subprocess_result.timed_out:
                logger.warning(
                    "Command timed out after %s seconds: %s",
                    timeout_seconds,
                    " ".join(command),
                )
                raise TimeoutError(
                    f"Subprocess timed out after {timeout_seconds} seconds.{detail}"
                )

            if subprocess_result.execution_error:
                raise RuntimeError(f"{subprocess_result.execution_error}{detail}")

            process = ProcessResult(
                subprocess_result.return_code,
                subprocess_result.stdout,
                subprocess_result.stderr,
            )
            exit_code = process.returncode

            output = process.stdout
            error_output = process.stderr
            if process.returncode == 4:
                marker_error = marker_error_line(error_output or "")
            combined_output = f"{output}\n{error_output}"
            logger.debug(output)

            # Check specifically for 'no tests found' case
            if process.returncode == 5:
                error = ValueError(
                    f"No Tests Found: Pytest did not find any tests to run.{detail}"
                )
                # Read now: the finally below deletes the temporary directory.
                setattr(error, _SKIP_REPORT_ATTR, _read_report(temp_report_file))
                raise error

            # Create error context if needed
            error_context = None
            if process.returncode != 0:
                error_context = create_error_context(
                    process.returncode, combined_output
                )

            # Always continue on collection errors but log warnings
            report_exists = os.path.isfile(temp_report_file)
            if (process.returncode in [1, 2, 5]) and not report_exists:
                error_details = (
                    error_context.error_message if error_context else combined_output
                )
                # Log warning but continue execution
                logger.warning(
                    "Test collection error occurred (code %s), but continuing execution: %s",
                    process.returncode,
                    error_details,
                )

            # Handle other error cases
            elif process.returncode == 3:
                # error_context is guaranteed non-None here: returncode != 0 above.
                assert error_context is not None  # noqa: S101
                logger.warning("Pytest internal error (exit 3): %s", combined_output)
                internal_lines = "\n".join(
                    line
                    for line in combined_output.splitlines()
                    if line.startswith("INTERNALERROR>")
                )
                prefix = f"{internal_lines}\n" if internal_lines else ""
                raise RuntimeError(
                    f"{prefix}Internal Error: {error_context.exit_code_meaning}."
                    f"{detail}"
                )
            elif process.returncode == 4:
                assert error_context is not None  # noqa: S101
                logger.warning("Pytest usage error (exit 4): %s", combined_output)
                raise ValueError(
                    f"Usage Error: {error_context.exit_code_meaning}.{detail}"
                )
            elif process.returncode > 5:
                # Handle plugin-specific exit codes
                assert error_context is not None  # noqa: S101
                logger.warning(
                    "Pytest plugin error (exit %s): %s",
                    process.returncode,
                    combined_output,
                )
                raise RuntimeError(
                    f"Plugin Error: {error_context.exit_code_meaning}.{detail}"
                )

            # Final check to ensure we have a report file
            if not report_exists:
                logger.warning("Pytest produced no report file: %s", combined_output)
                # Check for missing pytest module
                stderr = error_output or ""
                tool_error = check_tool_missing_error(
                    stderr, "pytest", python_executable
                )
                if tool_error:
                    raise RuntimeError(tool_error)

                base_msg = (
                    "Test execution completed but no report file was generated. "
                    "Check for configuration errors in pytest.ini or pytest plugins."
                )
                base_msg += detail
                raise RuntimeError(base_msg)

            file_contents = read_file(temp_report_file)
            parsed_results = parse_pytest_report(file_contents)

            # Add error context to the results
            parsed_results.error_context = error_context

            logger.debug(
                "Pytest execution completed successfully",
                extra={
                    "passed": parsed_results.summary.passed,
                    "failed": parsed_results.summary.failed,
                    "errors": parsed_results.summary.error,
                    "skipped": parsed_results.summary.skipped,
                    "duration": parsed_results.duration,
                },
            )

            return parsed_results

        except Exception as e:
            # Exit 5 (no tests selected) is not an error; callers report it.
            if exit_code != 5:
                command_line = " ".join(command)
                logger.error(
                    "Pytest execution failed",
                    extra={
                        "error": str(e),
                        "error_type": type(e).__name__,
                        "project_dir": project_dir,
                        "command": command_line,
                    },
                )
                logger.warning(
                    "Error during pytest execution: folder=%s command=%s",
                    project_dir,
                    command_line,
                )
            setattr(e, _COMMAND_ATTR, shown_command)
            setattr(e, _EXIT_CODE_ATTR, exit_code)
            setattr(e, _MARKER_ERROR_ATTR, marker_error)
            setattr(e, _DETAIL_ATTR, detail)
            setattr(e, _STDERR_ATTR, stderr_text)
            raise e

    except Exception as e:
        raise e
    finally:
        # Clean up temporary files unless keep_temp_files is True
        if not keep_temp_files and os.path.exists(temp_dir):
            try:
                shutil.rmtree(temp_dir)
            except Exception as cleanup_error:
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
) -> dict[str, Any]:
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
        Dictionary with test results containing the following keys:
        - verdict: RunVerdict (status, problems, exit_code); ERROR on any exception, with the message in problems
        - summary: Summary of test results as a formatted string
        - test_results: Complete PytestReport object with detailed test information
        - test_paths_note: Note when `testpaths` is set but no entry exists, or when the pytest config is not read (set on every run, explicit test paths included), else None; present on every return
        - exit_code: pytest's exit code, or None when pytest gave none (timeout, execution error); present on every return
        - marker_error: pytest's ERROR: line for a bad -m expression on exit 4, else None; present on every return
        - skip_report: The parsed PytestReport of an exit-5 run (no tests collected), when its report file was readable, else None; present on every return
        - workers_note: The `workers: ...` line for -n auto sizing, or None; present on every return
        - workers_serial: True when the resolved or pre-set -n auto worker count is 0; present on every return
        - timed_out: True when pytest hit timeout_seconds, else False; present on every return
        - error_message: The exception text without the appended stderr/stdout snippets, or None on success; present on every return
        - stderr: pytest's full stderr on an exception, or None (success, no stderr, or failure before pytest ran); present on every return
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

    # Neither raises; the plan is needed by both returns below.
    if effective is None:
        effective = effective_config(project_dir, markers, extra_args or [], env_vars)
    plan = resolve_workers(effective, env_vars)

    note = None
    try:
        if skip_default_test_folder or test_folder is not None:
            note = pytest_config_problem(project_dir)
        else:
            _, note = resolve_test_paths(project_dir, test_folder)
        test_results = run_tests(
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

        # Get formatted summary text for display
        summary_text = get_test_summary(test_results)

        # Also create a summary dict for compatibility with server.py
        summary_dict = {
            "passed": test_results.summary.passed,
            "failed": test_results.summary.failed,
            "error": test_results.summary.error,
            "skipped": test_results.summary.skipped,
            "collected": test_results.summary.collected,
            "deselected": test_results.summary.deselected,
            "duration": test_results.duration,
        }

        logger.debug(
            "Pytest code check completed",
            extra={
                "passed": test_results.summary.passed,
                "failed": test_results.summary.failed,
                "errors": test_results.summary.error,
                "skipped": test_results.summary.skipped,
            },
        )

        # Return both summary dict and formatted text
        verdict = classify_run(test_results)
        return {
            "verdict": verdict,
            "summary": summary_dict,  # Dictionary for server.py compatibility
            "summary_text": summary_text,  # Formatted string for display
            "test_results": test_results,
            "test_paths_note": note,
            "exit_code": verdict.exit_code,
            "marker_error": None,
            "skip_report": None,
            "workers_note": plan.note,
            "workers_serial": plan.serial,
            "timed_out": False,
            "error_message": None,
            "stderr": None,
        }

    except Exception as e:
        # Exit 5 (no tests selected) is not an error; callers report it.
        if getattr(e, _EXIT_CODE_ATTR, None) != 5:
            logger.error(
                "Pytest code check failed",
                extra={
                    "error": str(e),
                    "error_type": type(e).__name__,
                    "project_dir": project_dir,
                    "test_folder": test_folder,
                },
            )
        message = str(e)
        problems = [message]
        command = getattr(e, _COMMAND_ATTR, None)
        if command:
            problems.append(f"Command: {command}")
        # Exceptions raised before pytest ran carry neither attribute.
        detail = getattr(e, _DETAIL_ATTR, "")
        error_message = message.removesuffix(detail) if detail else message
        return {
            "verdict": RunVerdict(RunStatus.ERROR, problems, 0),
            "test_paths_note": note,
            "exit_code": getattr(e, _EXIT_CODE_ATTR, None),
            "marker_error": getattr(e, _MARKER_ERROR_ATTR, None),
            "skip_report": getattr(e, _SKIP_REPORT_ATTR, None),
            "workers_note": plan.note,
            "workers_serial": plan.serial,
            "timed_out": isinstance(e, TimeoutError),
            "error_message": error_message,
            "stderr": getattr(e, _STDERR_ATTR, "") or None,
        }
