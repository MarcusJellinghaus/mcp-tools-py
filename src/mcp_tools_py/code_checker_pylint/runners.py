"""Functions for running pylint analysis and processing results."""

import logging
import os

from mcp_tools_py.code_checker_pylint.jobs import resolve_pylint_jobs
from mcp_tools_py.code_checker_pylint.models import PylintResult
from mcp_tools_py.code_checker_pylint.parsers import parse_pylint_json_output
from mcp_tools_py.log_utils import log_function_call
from mcp_tools_py.utils.project_config import DEFAULT_CHECK_TIMEOUT
from mcp_tools_py.utils.subprocess_runner import (
    MAX_STDERR_IN_ERROR,
    check_tool_missing_error,
    execute_command,
    truncate_stderr,
)

logger = logging.getLogger(__name__)


@log_function_call
def get_pylint_results(
    project_dir: str,
    python_executable: str,
    extra_args: list[str] | None = None,
    target_directories: list[str] | None = None,
    timeout_seconds: int = DEFAULT_CHECK_TIMEOUT,
) -> PylintResult:
    """Runs pylint on the specified project directory and returns the results.

    Args:
        project_dir: The path to the project directory.
        extra_args: Optional list of extra pylint arguments to pass directly.
            Examples: ["--disable=C0114,C0116"], ["--enable=W0613", "--disable=C"]
        python_executable: Path to Python executable to use for running pylint. Already resolved by server.
        target_directories: List of directories to analyze relative to project_dir.
            Examples: ["src"], ["src", "tests"], ["mypackage", "tests"], ["."]
        timeout_seconds: Maximum seconds to wait for pylint.

    Returns:
        A PylintResult object containing the results of the pylint run.

    Raises:
        FileNotFoundError: If the project directory does not exist.
    """
    if not os.path.isdir(project_dir):
        raise FileNotFoundError(f"Project directory not found: {project_dir}")

    # Validate that target directories exist
    valid_directories = []
    for directory in target_directories or []:
        full_path = os.path.join(project_dir, directory)
        if os.path.exists(full_path):
            valid_directories.append(directory)
        else:
            logger.warning(
                "Target directory does not exist, skipping",
                extra={"directory": directory, "full_path": full_path},
            )

    if not valid_directories:
        error_message = (
            f"No valid target directories found. Checked: {target_directories}"
        )
        logger.error(
            "No valid directories to analyze",
            extra={
                "target_directories": target_directories,
                "project_dir": project_dir,
            },
        )
        return PylintResult(
            return_code=1,
            messages=[],
            error=error_message,
            raw_output=None,
        )

    jobs_arg, workers_note = resolve_pylint_jobs(project_dir, extra_args)

    logger.debug(
        "Starting pylint analysis",
        extra={
            "project_dir": project_dir,
            "extra_args": extra_args,
            "jobs_arg": jobs_arg,
            "target_directories": valid_directories,
        },
    )

    # The automatic --jobs goes before extra_args: pylint takes the last one,
    # so a caller's --jobs in a spelling detection misses still wins.
    pylint_command = [
        python_executable,
        "-m",
        "pylint",
        "--output-format=json",
        *([jobs_arg] if jobs_arg else []),
        *(extra_args or []),
        *valid_directories,
    ]

    # Execute the subprocess
    subprocess_result = execute_command(
        command=pylint_command, cwd=project_dir, timeout_seconds=timeout_seconds
    )

    # Report a timeout as a timeout: execute_command sets execution_error too
    if subprocess_result.timed_out:
        return PylintResult(
            return_code=1,
            messages=[],
            error=f"timed out after {timeout_seconds} seconds",
            raw_output=None,
            workers_note=workers_note,
            timed_out=True,
        )

    # Handle subprocess execution errors
    if subprocess_result.execution_error:
        stderr = subprocess_result.stderr or ""
        tool_error = check_tool_missing_error(stderr, "pylint", python_executable)
        if tool_error:
            return PylintResult(
                return_code=subprocess_result.return_code,
                messages=[],
                error=tool_error,
                raw_output=None,
                workers_note=workers_note,
            )
        error_msg = subprocess_result.execution_error
        if stderr.strip():
            error_msg += f" stderr: {truncate_stderr(stderr.strip())}"
        return PylintResult(
            return_code=subprocess_result.return_code,
            messages=[],
            error=error_msg,
            raw_output=None,
            workers_note=workers_note,
        )

    # Log subprocess results
    logger.debug(
        "Pylint subprocess completed",
        extra={
            "return_code": subprocess_result.return_code,
            "has_stdout": bool(subprocess_result.stdout),
            "has_stderr": bool(subprocess_result.stderr),
            "stdout_empty": not subprocess_result.stdout
            or subprocess_result.stdout.strip() == "",
            "stderr_empty": not subprocess_result.stderr
            or subprocess_result.stderr.strip() == "",
            "command_executed": " ".join(pylint_command),
        },
    )

    raw_output = subprocess_result.stdout
    stdout = raw_output or ""
    stderr = subprocess_result.stderr or ""
    return_code = subprocess_result.return_code

    # pylint could not run: no output at all, or the usage-error bit 32 set
    if not stdout.strip() or return_code & 32:
        tool_error = check_tool_missing_error(stderr, "pylint", python_executable)
        if tool_error:
            return PylintResult(
                return_code, [], error=tool_error, workers_note=workers_note
            )
        # Keep the end: a traceback names its cause in the last line
        detail = stderr.strip() or stdout.strip()
        if len(detail) > MAX_STDERR_IN_ERROR:
            detail = "..." + detail[-MAX_STDERR_IN_ERROR:]
        error = (
            f"pylint could not run (exit {return_code}): {detail}"
            if detail
            else f"pylint printed nothing (exit {return_code}); an argument in "
            "extra_args probably redirected the output (e.g. --output=FILE)."
        )
        return PylintResult(
            return_code,
            [],
            error=error,
            raw_output=raw_output or None,
            workers_note=workers_note,
        )

    # Parse pylint output from JSON
    messages, parse_error = parse_pylint_json_output(raw_output)

    if parse_error:
        return PylintResult(
            return_code=subprocess_result.return_code,
            messages=[],
            error=parse_error,
            raw_output=raw_output,
            workers_note=workers_note,
        )

    result = PylintResult(
        return_code=subprocess_result.return_code,
        messages=messages,
        raw_output=raw_output,
        workers_note=workers_note,
    )

    logger.debug(
        "Pylint analysis completed",
        extra={
            "return_code": subprocess_result.return_code,
            "messages_count": len(messages),
            "unique_codes": len(result.get_message_ids()),
        },
    )

    return result
