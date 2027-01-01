"""Tests for code_checker_lint_imports.runners module."""

import sys
from typing import Any
from unittest.mock import patch

import pytest

from mcp_tools_py.code_checker_lint_imports.runners import (
    _CONTRACT_HINT,
    LintImportsReport,
    _classify_state,
    _format_report,
    _parse_broken_contracts,
    _parse_summary,
    _parse_warnings,
    _strip_verbose_flags,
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
    WARNINGS_OUTPUT,
    WRAPPED_WARNING_OUTPUT,
)


class TestStripVerboseFlags:
    """_strip_verbose_flags removes -v / --verbose, leaves others alone."""

    def test_none_returns_empty_no_strip(self) -> None:
        cleaned, stripped = _strip_verbose_flags(None)
        assert cleaned == []
        assert stripped is False

    def test_empty_returns_empty_no_strip(self) -> None:
        cleaned, stripped = _strip_verbose_flags([])
        assert cleaned == []
        assert stripped is False

    def test_strips_verbose_long(self) -> None:
        cleaned, stripped = _strip_verbose_flags(["--verbose"])
        assert cleaned == []
        assert stripped is True

    def test_strips_verbose_short(self) -> None:
        cleaned, stripped = _strip_verbose_flags(["-v"])
        assert cleaned == []
        assert stripped is True

    def test_keeps_other_flags(self) -> None:
        cleaned, stripped = _strip_verbose_flags(["--contract", "layers", "--verbose"])
        assert cleaned == ["--contract", "layers"]
        assert stripped is True

    def test_no_verbose_no_strip(self) -> None:
        cleaned, stripped = _strip_verbose_flags(["--contract", "layers"])
        assert cleaned == ["--contract", "layers"]
        assert stripped is False


class TestParseSummary:
    """_parse_summary returns (kept, broken) or None."""

    def test_clean_output(self) -> None:
        assert _parse_summary(CLEAN_OUTPUT) == (3, 0)

    def test_broken_output(self) -> None:
        assert _parse_summary(BROKEN_OUTPUT) == (1, 1)

    def test_missing_returns_none(self) -> None:
        assert _parse_summary(MALFORMED_OUTPUT) is None

    def test_two_digit_numbers(self) -> None:
        text = "Contracts: 12 kept, 34 broken."
        assert _parse_summary(text) == (12, 34)


class TestParseBrokenContracts:
    """_parse_broken_contracts extracts ordered, deduped names."""

    def test_extracts_one(self) -> None:
        assert _parse_broken_contracts(BROKEN_OUTPUT) == ["Layered Architecture"]

    def test_extracts_multiple_in_order(self) -> None:
        text = "Foo BROKEN [1]\nBar KEPT\nBaz BROKEN [2]\nContracts: 1 kept, 2 broken."
        assert _parse_broken_contracts(text) == ["Foo", "Baz"]

    def test_returns_empty_when_none(self) -> None:
        assert _parse_broken_contracts(CLEAN_OUTPUT) == []

    def test_ignores_kept_lines(self) -> None:
        text = "Foo KEPT\nBar KEPT\nContracts: 2 kept, 0 broken."
        assert _parse_broken_contracts(text) == []

    def test_dedupes_repeats(self) -> None:
        text = "Foo BROKEN [1]\nFoo BROKEN [2]\nFoo BROKEN [3]\n"
        assert _parse_broken_contracts(text) == ["Foo"]


class TestParseWarnings:
    """_parse_warnings handles single-line and wrapped forms."""

    EXPECTED = (
        "No matches for ignored import mcp_coder.mcp_workspace_git -> "
        "mcp_workspace.git_operations."
    )

    def test_single_line(self) -> None:
        text = (
            "No matches for ignored import mcp_coder.mcp_workspace_git -> "
            "mcp_workspace.git_operations.\n"
        )
        assert _parse_warnings(text) == [self.EXPECTED]

    def test_wrapped_line(self) -> None:
        # Verbatim from issue #171 reproduction (note trailing space line 1).
        text = (
            "No matches for ignored import mcp_coder.mcp_workspace_git -> \n"
            "mcp_workspace.git_operations.\n"
        )
        assert _parse_warnings(text) == [self.EXPECTED]

    def test_in_full_output(self) -> None:
        assert _parse_warnings(WARNINGS_OUTPUT) == [self.EXPECTED]

    def test_in_wrapped_full_output(self) -> None:
        assert _parse_warnings(WRAPPED_WARNING_OUTPUT) == [self.EXPECTED]

    def test_multiple_warnings(self) -> None:
        text = (
            "No matches for ignored import a.b -> c.d.\n"
            "Some progress chatter\n"
            "No matches for ignored import e.f -> g.h.i.\n"
        )
        result = _parse_warnings(text)
        assert result == [
            "No matches for ignored import a.b -> c.d.",
            "No matches for ignored import e.f -> g.h.i.",
        ]

    def test_no_warnings(self) -> None:
        assert _parse_warnings(CLEAN_OUTPUT) == []


class TestClassifyState:
    """_classify_state full 3x3 truth table."""

    def test_rc0_clean_summary_passed(self) -> None:
        assert _classify_state(0, (3, 0)) == "PASSED"

    def test_rc0_broken_summary_error(self) -> None:
        # rc=0 with broken>0 is contradictory -> ERROR
        assert _classify_state(0, (1, 1)) == "ERROR"

    def test_rc0_no_summary_error(self) -> None:
        assert _classify_state(0, None) == "ERROR"

    def test_rc1_clean_summary_error(self) -> None:
        # rc!=0 with broken=0 is contradictory -> ERROR
        assert _classify_state(1, (3, 0)) == "ERROR"

    def test_rc1_broken_summary_broken(self) -> None:
        assert _classify_state(1, (1, 1)) == "BROKEN"

    def test_rc1_no_summary_error(self) -> None:
        assert _classify_state(1, None) == "ERROR"


class TestFormatReport:
    """_format_report assembles the structured string with line cap."""

    def test_passed_header_first_line(self) -> None:
        result = _format_report(
            state="PASSED",
            summary=(3, 0),
            broken_contracts=[],
            warnings=[],
            raw_body="some body",
            info_lines=[],
        )
        first_line = result.splitlines()[0]
        assert first_line == "=== PASSED ==="

    def test_info_line_appears_above_header(self) -> None:
        result = _format_report(
            state="PASSED",
            summary=(3, 0),
            broken_contracts=[],
            warnings=[],
            raw_body="body",
            info_lines=["[Info: stripped --verbose/-v from extra_args]"],
        )
        lines = result.splitlines()
        assert lines[0] == "[Info: stripped --verbose/-v from extra_args]"
        assert lines[1] == "=== PASSED ==="

    def test_two_info_lines_render_in_order_above_header(self) -> None:
        result = _format_report(
            state="PASSED",
            summary=(3, 0),
            broken_contracts=[],
            warnings=[],
            raw_body="body",
            info_lines=["[Info: first]", "[Info: second]"],
        )
        lines = result.splitlines()
        assert lines[0] == "[Info: first]"
        assert lines[1] == "[Info: second]"
        assert lines[2] == "=== PASSED ==="

    def test_summary_line_when_present(self) -> None:
        result = _format_report(
            state="PASSED",
            summary=(3, 0),
            broken_contracts=[],
            warnings=[],
            raw_body="body",
            info_lines=[],
        )
        assert "Contracts: 3 kept, 0 broken" in result

    def test_broken_state_lists_contracts(self) -> None:
        result = _format_report(
            state="BROKEN",
            summary=(1, 2),
            broken_contracts=["Foo", "Bar"],
            warnings=[],
            raw_body="body",
            info_lines=[],
        )
        assert "=== BROKEN: 2 of 3 contracts failed ===" in result
        assert "Broken contracts:" in result
        assert "  - Foo" in result
        assert "  - Bar" in result

    def test_warnings_listed(self) -> None:
        result = _format_report(
            state="PASSED",
            summary=(1, 0),
            broken_contracts=[],
            warnings=["No matches for ignored import a -> b."],
            raw_body="body",
            info_lines=[],
        )
        assert "Warnings:" in result
        assert "  - No matches for ignored import a -> b." in result

    def test_error_state_no_summary_no_broken_list(self) -> None:
        result = _format_report(
            state="ERROR",
            summary=None,
            broken_contracts=[],
            warnings=[],
            raw_body="raw error text",
            info_lines=[],
        )
        assert result.splitlines()[0] == (
            "=== ERROR: lint-imports output could not be parsed ==="
        )
        assert "Contracts:" not in result
        assert "Broken contracts:" not in result
        assert "raw error text" in result

    def test_line_cap_appends_contract_hint(self) -> None:
        large_body = "\n".join(f"line {i}" for i in range(1000))
        result = _format_report(
            state="PASSED",
            summary=(3, 0),
            broken_contracts=[],
            warnings=[],
            raw_body=large_body,
            info_lines=[],
        )
        last_line = result.splitlines()[-1]
        assert last_line == _CONTRACT_HINT
        assert "omitted ...]" in result

    def test_empty_body_substituted(self) -> None:
        result = _format_report(
            state="PASSED",
            summary=(3, 0),
            broken_contracts=[],
            warnings=[],
            raw_body="   \n  \n",
            info_lines=[],
        )
        assert "(no output)" in result
        # First non-empty line is still the header.
        non_empty = [line for line in result.splitlines() if line.strip()]
        assert non_empty[0] == "=== PASSED ==="


class TestRunLintImportsCheckImpl:
    """Orchestrator integration tests with mocked execute_command."""

    @patch(f"{MODULE_PATH}.execute_command")
    def test_clean_run_starts_with_passed_header(self, mock_exec: Any) -> None:
        mock_exec.return_value = make_command_result(return_code=0, stdout=CLEAN_OUTPUT)
        result = run_lint_imports_check_impl(
            lint_imports_binary="/usr/bin/lint-imports",
            project_dir="/project",
            python_executable=sys.executable,
        )
        first = result.splitlines()[0]
        assert first == "=== PASSED ==="
        assert "Contracts: 3 kept, 0 broken" in result

    @patch(f"{MODULE_PATH}.execute_command")
    def test_broken_run_lists_contract(self, mock_exec: Any) -> None:
        mock_exec.return_value = make_command_result(
            return_code=1, stdout=BROKEN_OUTPUT
        )
        result = run_lint_imports_check_impl(
            lint_imports_binary="/usr/bin/lint-imports",
            project_dir="/project",
            python_executable=sys.executable,
        )
        first = result.splitlines()[0]
        assert first == "=== BROKEN: 1 of 2 contracts failed ==="
        assert "Layered Architecture" in result

    @patch(f"{MODULE_PATH}.execute_command")
    def test_error_when_no_summary(self, mock_exec: Any) -> None:
        mock_exec.return_value = make_command_result(
            return_code=2, stdout="", stderr=MALFORMED_OUTPUT
        )
        with pytest.raises(ToolFailure) as exc_info:
            run_lint_imports_check_impl(
                lint_imports_binary="/usr/bin/lint-imports",
                project_dir="/project",
                python_executable=sys.executable,
            )
        result = str(exc_info.value)
        first = result.splitlines()[0]
        assert first == ("=== ERROR: lint-imports output could not be parsed ===")
        assert "Could not read any configuration" in result

    @patch(f"{MODULE_PATH}.execute_command")
    def test_verbose_stripped_with_info_line(self, mock_exec: Any) -> None:
        mock_exec.return_value = make_command_result(return_code=0, stdout=CLEAN_OUTPUT)
        result = run_lint_imports_check_impl(
            lint_imports_binary="/usr/bin/lint-imports",
            project_dir="/project",
            extra_args=["--verbose"],
            python_executable=sys.executable,
        )
        lines = result.splitlines()
        assert lines[0] == "[Info: stripped --verbose/-v from extra_args]"
        assert lines[1] == "=== PASSED ==="
        cmd = mock_exec.call_args[0][0]
        assert "--verbose" not in cmd
        assert "-v" not in cmd

    @patch(f"{MODULE_PATH}.execute_command")
    def test_short_verbose_stripped(self, mock_exec: Any) -> None:
        mock_exec.return_value = make_command_result(return_code=0, stdout=CLEAN_OUTPUT)
        result = run_lint_imports_check_impl(
            lint_imports_binary="/usr/bin/lint-imports",
            project_dir="/project",
            extra_args=["-v"],
            python_executable=sys.executable,
        )
        lines = result.splitlines()
        assert lines[0] == "[Info: stripped --verbose/-v from extra_args]"
        cmd = mock_exec.call_args[0][0]
        assert "-v" not in cmd

    @patch(f"{MODULE_PATH}.execute_command")
    def test_long_output_truncates(self, mock_exec: Any) -> None:
        big_stdout = (
            CLEAN_OUTPUT + "\n" + "\n".join(f"detail line {i}" for i in range(1000))
        )
        mock_exec.return_value = make_command_result(return_code=0, stdout=big_stdout)
        result = run_lint_imports_check_impl(
            lint_imports_binary="/usr/bin/lint-imports",
            project_dir="/project",
            python_executable=sys.executable,
        )
        last = result.splitlines()[-1]
        assert last == _CONTRACT_HINT
        assert result.splitlines()[0] == "=== PASSED ==="

    @patch(f"{MODULE_PATH}.execute_command")
    def test_empty_output_does_not_crash(self, mock_exec: Any) -> None:
        mock_exec.return_value = make_command_result(
            return_code=0, stdout="", stderr=""
        )
        with pytest.raises(ToolFailure) as exc_info:
            run_lint_imports_check_impl(
                lint_imports_binary="/usr/bin/lint-imports",
                project_dir="/project",
                python_executable=sys.executable,
            )
        result = str(exc_info.value)
        assert "(no output)" in result
        assert result.splitlines()[0].startswith("===")

    @patch(f"{MODULE_PATH}.execute_command")
    def test_command_construction_uses_cleaned_args(self, mock_exec: Any) -> None:
        mock_exec.return_value = make_command_result(return_code=0, stdout=CLEAN_OUTPUT)
        run_lint_imports_check_impl(
            lint_imports_binary="/usr/bin/lint-imports",
            project_dir="/project",
            extra_args=["--contract", "layers", "--verbose"],
            python_executable=sys.executable,
        )
        cmd = mock_exec.call_args[0][0]
        assert cmd == ["/usr/bin/lint-imports", "--contract", "layers"]
        assert mock_exec.call_args.kwargs["cwd"] == "/project"


class TestRunLintImportsTimeout:
    """Timeout and execution-error reporting."""

    @patch(f"{MODULE_PATH}.execute_command")
    def test_timeout_reports_timeout(self, mock_exec: Any) -> None:
        """A killed run reports the timeout, not a parse failure."""
        mock_exec.return_value = make_command_result(
            timed_out=True,
            execution_error="Process timed out after 45 seconds",
        )

        with pytest.raises(ToolFailure) as exc_info:
            run_lint_imports_check_impl(
                lint_imports_binary="/usr/bin/lint-imports",
                project_dir="/project",
                timeout_seconds=45,
                python_executable=sys.executable,
            )

        result = str(exc_info.value)
        first = next(line for line in result.splitlines() if line.strip())
        assert "ERROR" in first
        assert "timed out" in first
        assert "45" in first
        assert "could not be parsed" not in result

    @patch(f"{MODULE_PATH}.execute_command")
    def test_timeout_with_stripped_flags_has_no_info_line(self, mock_exec: Any) -> None:
        """The state header stays the first non-empty line on a timeout."""
        mock_exec.return_value = make_command_result(
            timed_out=True,
            execution_error="Process timed out after 45 seconds",
        )

        with pytest.raises(ToolFailure) as exc_info:
            run_lint_imports_check_impl(
                lint_imports_binary="/usr/bin/lint-imports",
                project_dir="/project",
                extra_args=["--verbose"],
                timeout_seconds=45,
                python_executable=sys.executable,
            )

        assert str(exc_info.value).splitlines() == [
            "=== ERROR: lint-imports timed out after 45 seconds ==="
        ]

    @patch(f"{MODULE_PATH}.execute_command")
    def test_execution_error_reports_cause(self, mock_exec: Any) -> None:
        """An execution error is reported instead of a parse failure."""
        mock_exec.return_value = make_command_result(
            timed_out=False,
            execution_error="FileNotFoundError: lint-imports",
        )

        with pytest.raises(ToolFailure) as exc_info:
            run_lint_imports_check_impl(
                lint_imports_binary="/usr/bin/lint-imports",
                project_dir="/project",
                python_executable=sys.executable,
            )

        result = str(exc_info.value)
        first = next(line for line in result.splitlines() if line.strip())
        assert "ERROR" in first
        assert "FileNotFoundError: lint-imports" in first
        assert "could not be parsed" not in result

    @patch(f"{MODULE_PATH}.execute_command")
    def test_forwards_timeout_seconds(self, mock_exec: Any) -> None:
        """The configured timeout reaches execute_command."""
        mock_exec.return_value = make_command_result(return_code=0, stdout=CLEAN_OUTPUT)

        run_lint_imports_check_impl(
            lint_imports_binary="/usr/bin/lint-imports",
            project_dir="/project",
            timeout_seconds=45,
            python_executable=sys.executable,
        )

        assert mock_exec.call_args.kwargs["timeout_seconds"] == 45

    @patch(f"{MODULE_PATH}.execute_command")
    def test_default_timeout_seconds(self, mock_exec: Any) -> None:
        """Without an explicit value the shared default is used."""
        mock_exec.return_value = make_command_result(return_code=0, stdout=CLEAN_OUTPUT)

        run_lint_imports_check_impl(
            lint_imports_binary="/usr/bin/lint-imports",
            project_dir="/project",
            python_executable=sys.executable,
        )

        assert mock_exec.call_args.kwargs["timeout_seconds"] == 120


class TestLintImportsReport:
    """lint_imports_report returns the report text and the timeout flag."""

    @patch(f"{MODULE_PATH}.execute_command")
    def test_timeout_sets_timed_out(self, mock_exec: Any) -> None:
        """A killed run is flagged, with the same text the public runner returns."""
        mock_exec.return_value = make_command_result(
            timed_out=True,
            execution_error="Process timed out after 5 seconds",
        )

        report = lint_imports_report(
            "/usr/bin/lint-imports",
            "/project",
            timeout_seconds=5,
            python_executable=sys.executable,
        )

        assert report == LintImportsReport(
            text="=== ERROR: lint-imports timed out after 5 seconds ===",
            timed_out=True,
            failed=True,
        )

    @patch(f"{MODULE_PATH}.execute_command")
    def test_passed_run_is_not_timed_out(self, mock_exec: Any) -> None:
        """A completed run is not flagged."""
        mock_exec.return_value = make_command_result(return_code=0, stdout=CLEAN_OUTPUT)

        report = lint_imports_report(
            "/usr/bin/lint-imports",
            "/project",
            python_executable=sys.executable,
        )

        assert report.timed_out is False
        assert report.text.splitlines()[0] == "=== PASSED ==="

    @patch(f"{MODULE_PATH}.execute_command")
    def test_completed_run_carries_its_output(self, mock_exec: Any) -> None:
        """`output` is lint-imports' combined output, uncapped."""
        mock_exec.return_value = make_command_result(
            return_code=1, stdout="out line", stderr="ValueError: bad config"
        )

        report = lint_imports_report(
            "/usr/bin/lint-imports",
            "/project",
            python_executable=sys.executable,
        )

        assert report.output == "out line\nValueError: bad config"

    @patch(f"{MODULE_PATH}.execute_command")
    def test_execution_error_is_not_timed_out(self, mock_exec: Any) -> None:
        """An execution error that is not a timeout is not flagged."""
        mock_exec.return_value = make_command_result(
            timed_out=False,
            execution_error="FileNotFoundError: lint-imports",
        )

        report = lint_imports_report(
            "/usr/bin/lint-imports",
            "/project",
            python_executable=sys.executable,
        )

        assert report.timed_out is False
        assert "FileNotFoundError: lint-imports" in report.text

    @patch(f"{MODULE_PATH}.execute_command")
    def test_public_runner_returns_report_text(self, mock_exec: Any) -> None:
        """run_lint_imports_check_impl returns exactly the report text."""
        mock_exec.return_value = make_command_result(
            return_code=1, stdout=BROKEN_OUTPUT
        )
        kwargs: dict[str, Any] = {
            "lint_imports_binary": "/usr/bin/lint-imports",
            "project_dir": "/project",
            "python_executable": sys.executable,
        }

        assert run_lint_imports_check_impl(**kwargs) == (
            lint_imports_report(**kwargs).text
        )
