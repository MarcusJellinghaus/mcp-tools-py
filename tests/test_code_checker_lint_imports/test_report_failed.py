"""`LintImportsReport.failed`: lint-imports could not run or its output is unreadable."""

import sys
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from mcp_tools_py.code_checker_lint_imports.runners import (
    lint_imports_report,
    run_lint_imports_check_impl,
)
from mcp_tools_py.utils.tool_wrapper import ToolFailure
from tests.conftest import make_command_result
from tests.test_code_checker_lint_imports._fixtures import (
    BROKEN_OUTPUT,
    CLEAN_OUTPUT,
    MALFORMED_OUTPUT,
    MODULE_PATH,
)

# Captured from import-linter 2.x on 2026-12-28 (a module with a syntax error).
SYNTAX_ERROR_OUTPUT = """\
Syntax error in 
C:\\proj\\pkg\\bad.py, line 1: def broken(:
"""

# Captured from import-linter 2.x on 2026-12-28 (`--no-such-option`).
USAGE_ERROR_OUTPUT = """\
Usage: lint-imports [OPTIONS] [CONFIG_FILES]...
Try 'lint-imports --help' for help.

Error: No such option '--no-such-option'.
"""

_ARGS: dict[str, Any] = {
    "lint_imports_binary": "/usr/bin/lint-imports",
    "project_dir": "/project",
    "python_executable": sys.executable,
}


@pytest.mark.parametrize(
    ("return_code", "stdout", "stderr", "failed"),
    [
        pytest.param(0, CLEAN_OUTPUT, "", False, id="kept"),
        pytest.param(1, BROKEN_OUTPUT, "", False, id="broken"),
        pytest.param(1, SYNTAX_ERROR_OUTPUT, "", False, id="syntax-error"),
        pytest.param(1, MALFORMED_OUTPUT, "", True, id="no-config"),
        pytest.param(2, "", USAGE_ERROR_OUTPUT, True, id="unknown-option"),
        pytest.param(0, "", "", True, id="no-output"),
    ],
)
@patch(f"{MODULE_PATH}.execute_command")
def test_completed_run_failed_flag(
    mock_exec: Any, return_code: int, stdout: str, stderr: str, failed: bool
) -> None:
    """Only output that is neither a verdict nor a syntax error is a failure."""
    mock_exec.return_value = make_command_result(
        return_code=return_code, stdout=stdout, stderr=stderr
    )

    report = lint_imports_report(**_ARGS)

    assert report.failed is failed


@pytest.mark.parametrize(
    ("timed_out", "execution_error"),
    [
        pytest.param(True, "Process timed out after 5 seconds", id="timeout"),
        pytest.param(False, "FileNotFoundError: lint-imports", id="execution-error"),
    ],
)
@patch(f"{MODULE_PATH}.execute_command")
def test_run_that_did_not_complete_failed(
    mock_exec: Any, timed_out: bool, execution_error: str
) -> None:
    """A timeout or an execution error means lint-imports did not run."""
    mock_exec.return_value = make_command_result(
        timed_out=timed_out, execution_error=execution_error
    )

    assert lint_imports_report(**_ARGS).failed is True


@patch(f"{MODULE_PATH}.execute_command")
@patch(f"{MODULE_PATH}.locate_packages", return_value="probe crashed")
def test_locate_failure_failed(
    _mock_locate: Any, mock_exec: Any, tmp_path: Path
) -> None:
    """A root package that could not be located stops the run: a failure."""
    (tmp_path / ".importlinter").write_text(
        "[importlinter]\nroot_package = pkg\n", encoding="utf-8"
    )

    report = lint_imports_report(**{**_ARGS, "project_dir": str(tmp_path)})

    assert report.failed is True
    mock_exec.assert_not_called()


@patch(f"{MODULE_PATH}.execute_command")
def test_impl_raises_report_text_when_failed(mock_exec: Any) -> None:
    """The MCP-only runner raises the unchanged report text."""
    mock_exec.return_value = make_command_result(return_code=1, stdout=MALFORMED_OUTPUT)

    with pytest.raises(ToolFailure) as exc_info:
        run_lint_imports_check_impl(**_ARGS)

    assert str(exc_info.value) == lint_imports_report(**_ARGS).text


@patch(f"{MODULE_PATH}.execute_command")
def test_impl_returns_syntax_error_report(mock_exec: Any) -> None:
    """A syntax error in the checked code is a reply, not a failure."""
    mock_exec.return_value = make_command_result(
        return_code=1, stdout=SYNTAX_ERROR_OUTPUT
    )

    result = run_lint_imports_check_impl(**_ARGS)

    assert "Syntax error in" in result
