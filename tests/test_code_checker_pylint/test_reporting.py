"""Unit tests for pylint reporting module."""

import os
import sys
from unittest.mock import patch

import pytest

from mcp_tools_py.code_checker_pylint.models import PylintMessage, PylintResult
from mcp_tools_py.code_checker_pylint.reporting import (
    _group_and_sort_issues,
    get_direct_instruction_for_pylint_code,
    get_prompt_for_known_pylint_code,
    get_prompt_for_unknown_pylint_code,
    get_pylint_prompt,
)
from mcp_tools_py.utils.report_budget import (
    DETAIL_HINT,
    LOCATION_HINT,
    LOCATIONS_PER_RULE,
)
from mcp_tools_py.utils.tool_wrapper import ToolFailure


def _make_message(
    message_id: str = "W0612",
    symbol: str = "unused-variable",
    msg_type: str = "warning",
    line: int = 1,
) -> PylintMessage:
    """Helper to create a PylintMessage with sensible defaults."""
    return PylintMessage(
        type=msg_type,
        module="test_module",
        obj="test_obj",
        line=line,
        column=0,
        path="test.py",
        symbol=symbol,
        message="test message",
        message_id=message_id,
    )


class TestGroupAndSortIssues:
    """Test cases for _group_and_sort_issues helper."""

    def test_empty_messages(self) -> None:
        """Empty list returns empty list."""
        result = _group_and_sort_issues([])
        assert result == []

    def test_single_issue_type(self) -> None:
        """One message_id returns a single group."""
        msgs = [_make_message("W0612", "unused-variable", "warning")]
        result = _group_and_sort_issues(msgs)
        assert len(result) == 1
        assert result[0].message_id == "W0612"
        assert result[0].symbol == "unused-variable"
        assert result[0].type == "warning"
        assert result[0].messages == msgs

    def test_severity_ordering(self) -> None:
        """Fatal before error before warning before refactor before convention."""
        msgs = [
            _make_message("C0411", "wrong-import-order", "convention"),
            _make_message("E0602", "undefined-variable", "error"),
            _make_message("F0001", "fatal-error", "fatal"),
            _make_message("W0612", "unused-variable", "warning"),
            _make_message("R0902", "too-many-instance-attributes", "refactor"),
        ]
        result = _group_and_sort_issues(msgs)
        types = [g.type for g in result]
        assert types == ["fatal", "error", "warning", "refactor", "convention"]

    def test_frequency_ordering_within_same_severity(self) -> None:
        """More occurrences first among same severity level."""
        msgs = [
            _make_message("W0612", "unused-variable", "warning", line=1),
            _make_message("W0613", "unused-argument", "warning", line=2),
            _make_message("W0613", "unused-argument", "warning", line=3),
            _make_message("W0613", "unused-argument", "warning", line=4),
        ]
        result = _group_and_sort_issues(msgs)
        assert len(result) == 2
        assert result[0].message_id == "W0613"  # 3 occurrences
        assert result[1].message_id == "W0612"  # 1 occurrence

    def test_severity_takes_precedence_over_frequency(self) -> None:
        """1 error sorts before 10 conventions."""
        msgs = [_make_message("E0602", "undefined-variable", "error")]
        msgs += [
            _make_message("C0411", "wrong-import-order", "convention", line=i)
            for i in range(10)
        ]
        result = _group_and_sort_issues(msgs)
        assert result[0].message_id == "E0602"
        assert result[1].message_id == "C0411"

    def test_group_contains_all_messages(self) -> None:
        """Each group has all messages for that message_id."""
        msgs = [
            _make_message("W0612", "unused-variable", "warning", line=1),
            _make_message("W0612", "unused-variable", "warning", line=2),
            _make_message("W0612", "unused-variable", "warning", line=3),
        ]
        result = _group_and_sort_issues(msgs)
        assert len(result) == 1
        assert len(result[0].messages) == 3
        assert {m.line for m in result[0].messages} == {1, 2, 3}


class TestGetDirectInstructionForPylintCode:
    """Test cases for get_direct_instruction_for_pylint_code function."""

    def test_known_codes(self) -> None:
        """Test instructions for known pylint codes."""
        # Test a few known codes
        instruction_r0902 = get_direct_instruction_for_pylint_code("R0902")
        assert (
            instruction_r0902 is not None and "Refactor the class" in instruction_r0902
        )

        instruction_c0411 = get_direct_instruction_for_pylint_code("C0411")
        assert (
            instruction_c0411 is not None
            and "Organize your imports" in instruction_c0411
        )

        instruction_w0612 = get_direct_instruction_for_pylint_code("W0612")
        assert (
            instruction_w0612 is not None
            and "use the variable or remove" in instruction_w0612
        )

        instruction_w0621 = get_direct_instruction_for_pylint_code("W0621")
        assert (
            instruction_w0621 is not None
            and "Avoid shadowing variables" in instruction_w0621
        )

        instruction_w0311 = get_direct_instruction_for_pylint_code("W0311")
        assert instruction_w0311 is not None and "4 spaces" in instruction_w0311

    def test_unknown_code(self) -> None:
        """Test that unknown codes return None."""
        assert get_direct_instruction_for_pylint_code("X9999") is None
        assert get_direct_instruction_for_pylint_code("") is None
        assert get_direct_instruction_for_pylint_code("INVALID") is None


class TestGetPromptForKnownPylintCode:
    """Test cases for get_prompt_for_known_pylint_code function."""

    def test_known_code_with_messages(self) -> None:
        """Test generating prompt for a known code with messages."""
        messages = [
            PylintMessage(
                type="warning",
                module="test_module",
                obj="test_function",
                line=10,
                column=5,
                path="/home/user/project/src/test.py",
                symbol="unused-variable",
                message="Unused variable 'x'",
                message_id="W0612",
            ),
            PylintMessage(
                type="warning",
                module="test_module",
                obj="another_function",
                line=20,
                column=10,
                path="/home/user/project/src/test.py",
                symbol="unused-variable",
                message="Unused variable 'y'",
                message_id="W0612",
            ),
        ]

        result = PylintResult(return_code=0, messages=messages)
        prompt = get_prompt_for_known_pylint_code(
            "W0612", "/home/user/project", result, "HEADER LINE"
        )

        assert prompt is not None
        assert prompt.startswith("HEADER LINE\n")
        assert "use the variable or remove" in prompt
        path = os.path.join("src", "test.py")
        assert prompt.endswith(
            "Locations:\n"
            f"- {path}: 10 — Unused variable 'x'\n"
            f"- {path}: 20 — Unused variable 'y'"
        )
        assert '"module"' not in prompt

    def test_unknown_code_returns_none(self) -> None:
        """Test that unknown codes return None."""
        messages = [
            PylintMessage(
                type="error",
                module="test",
                obj="",
                line=1,
                column=1,
                path="test.py",
                symbol="unknown",
                message="Test",
                message_id="X9999",
            ),
        ]

        result = PylintResult(return_code=0, messages=messages)
        prompt = get_prompt_for_known_pylint_code("X9999", "/project", result, "H")

        assert prompt is None


class TestGetPromptForUnknownPylintCode:
    """Test cases for get_prompt_for_unknown_pylint_code function."""

    def test_unknown_code_prompt(self) -> None:
        """Test generating prompt for an unknown code."""
        messages = [
            PylintMessage(
                type="error",
                module="test_module",
                obj="test_function",
                line=10,
                column=5,
                path="/home/user/project/src/test.py",
                symbol="some-unknown-check",
                message="Some unknown issue",
                message_id="X9999",
            ),
        ]

        result = PylintResult(return_code=0, messages=messages)
        prompt = get_prompt_for_unknown_pylint_code(
            "X9999", "/home/user/project", result, "HEADER LINE"
        )

        assert prompt is not None
        assert prompt.startswith("HEADER LINE\n")
        assert "X9999" in prompt
        assert "some-unknown-check" in prompt
        assert "Please do two things:" in prompt
        assert "provide 1 direct instruction" in prompt
        assert "apply that instruction" in prompt
        path = os.path.join("src", "test.py")
        assert prompt.endswith(f"Locations:\n- {path}: 10 — Some unknown issue")

    def test_multiple_messages_same_code(self) -> None:
        """Test generating prompt for multiple messages with the same unknown code."""
        messages = [
            PylintMessage(
                type="error",
                module="module1",
                obj="func1",
                line=10,
                column=5,
                path="/project/src/file1.py",
                symbol="custom-check",
                message="Issue 1",
                message_id="Z0001",
            ),
            PylintMessage(
                type="error",
                module="module2",
                obj="func2",
                line=20,
                column=10,
                path="/project/src/file2.py",
                symbol="custom-check",
                message="Issue 2",
                message_id="Z0001",
            ),
        ]

        result = PylintResult(return_code=0, messages=messages)
        prompt = get_prompt_for_unknown_pylint_code("Z0001", "/project", result, "H")

        assert prompt is not None
        assert "Z0001" in prompt
        assert "custom-check" in prompt
        assert f"- {os.path.join('src', 'file1.py')}: 10 — Issue 1" in prompt
        assert f"- {os.path.join('src', 'file2.py')}: 20 — Issue 2" in prompt


class TestGetPylintPrompt:
    """Test cases for get_pylint_prompt function."""

    def test_get_pylint_prompt_includes_warning_codes(self) -> None:
        """Warning-level codes are included in output (no category filtering)."""
        messages = [
            PylintMessage(
                type="warning",
                module="test_module",
                obj="my_function",
                line=5,
                column=0,
                path="/project/src/test.py",
                symbol="unused-argument",
                message="Unused argument 'arg'",
                message_id="W0613",
            ),
        ]
        mock_result = PylintResult(return_code=4, messages=messages)

        with patch(
            "mcp_tools_py.code_checker_pylint.reporting.get_pylint_results",
            return_value=mock_result,
        ):
            prompt, _ = get_pylint_prompt("/project", python_executable=sys.executable)

        assert prompt is not None
        assert "W0613" in prompt


class TestGetPylintPromptMaxIssues:
    """Test cases for get_pylint_prompt with max_issues parameter."""

    def _make_messages(
        self,
        specs: list[tuple[str, str, str, int]],
    ) -> list[PylintMessage]:
        """Create messages from specs: [(message_id, symbol, type, count), ...]."""
        messages: list[PylintMessage] = []
        for message_id, symbol, msg_type, count in specs:
            for i in range(count):
                messages.append(
                    PylintMessage(
                        type=msg_type,
                        module="test_module",
                        obj=f"func_{i}",
                        line=10 + i,
                        column=0,
                        path=f"/project/src/file_{i}.py",
                        symbol=symbol,
                        message=f"Issue {message_id} occurrence {i}",
                        message_id=message_id,
                    )
                )
        return messages

    def test_zero_issues_returns_none(self) -> None:
        """No messages returns None (unchanged behavior)."""
        mock_result = PylintResult(return_code=0, messages=[])
        with patch(
            "mcp_tools_py.code_checker_pylint.reporting.get_pylint_results",
            return_value=mock_result,
        ):
            result, _ = get_pylint_prompt("/project", python_executable=sys.executable)
        assert result is None

    def test_max_issues_default_one_detail_plus_summary(self) -> None:
        """Default max_issues=1: first type detailed, rest in summary."""
        messages = self._make_messages(
            [
                ("E0602", "undefined-variable", "error", 3),
                ("W0613", "unused-argument", "warning", 4),
                ("C0411", "wrong-import-order", "convention", 2),
            ]
        )
        mock_result = PylintResult(return_code=4, messages=messages)

        with patch(
            "mcp_tools_py.code_checker_pylint.reporting.get_pylint_results",
            return_value=mock_result,
        ):
            prompt, _ = get_pylint_prompt("/project", python_executable=sys.executable)

        assert prompt is not None
        assert prompt.startswith("pylint found 9 issues across 3 rules\n\n")
        # First type (error, highest severity) should be detailed
        assert (
            "pylint found 3 issues with rule E0602 undefined-variable (src: 3)."
            in prompt
        )
        # Summary section for remaining types
        assert "- W0613 unused-argument: 4 occurrences (src: 4)" in prompt
        assert "- C0411 wrong-import-order: 2 occurrences (src: 2)" in prompt
        assert "--- 2 additional rules found (6 occurrences) ---" in prompt
        assert prompt.endswith(DETAIL_HINT)

    def test_max_issues_zero_stats_only(self) -> None:
        """max_issues=0: only stats, no detailed output."""
        messages = self._make_messages(
            [
                ("E0602", "undefined-variable", "error", 3),
                ("W0613", "unused-argument", "warning", 4),
            ]
        )
        mock_result = PylintResult(return_code=4, messages=messages)

        with patch(
            "mcp_tools_py.code_checker_pylint.reporting.get_pylint_results",
            return_value=mock_result,
        ):
            prompt, _ = get_pylint_prompt(
                "/project", python_executable=sys.executable, max_issues=0
            )

        assert prompt == (
            "pylint found 7 issues across 2 rules\n"
            "\n"
            "- E0602 undefined-variable: 3 occurrences (src: 3)\n"
            "- W0613 unused-argument: 4 occurrences (src: 4)\n"
            "\n"
            "Use max_issues>=1 to see details for one or more issue types."
        )
        # No detailed location data (no JSON blocks)
        assert "locations in the source code" not in prompt
        assert '"path"' not in prompt

    def test_max_issues_zero_split_across_dirs(self) -> None:
        """max_issues=0: split counts each top-level directory."""
        messages = self._make_messages([("W0613", "unused-argument", "warning", 4)])
        messages[3] = messages[3]._replace(path="/project/tests/test_a.py")
        mock_result = PylintResult(return_code=4, messages=messages)

        with patch(
            "mcp_tools_py.code_checker_pylint.reporting.get_pylint_results",
            return_value=mock_result,
        ):
            prompt, _ = get_pylint_prompt(
                "/project", python_executable=sys.executable, max_issues=0
            )

        assert prompt is not None
        assert "- W0613 unused-argument: 4 occurrences (src: 3, tests: 1)" in prompt

    def test_single_issue_singular_wording(self) -> None:
        """One issue uses singular wording in total line and header."""
        messages = self._make_messages([("W0612", "unused-variable", "warning", 1)])
        mock_result = PylintResult(return_code=4, messages=messages)

        with patch(
            "mcp_tools_py.code_checker_pylint.reporting.get_pylint_results",
            return_value=mock_result,
        ):
            prompt, _ = get_pylint_prompt("/project", python_executable=sys.executable)
            stats, _ = get_pylint_prompt(
                "/project", python_executable=sys.executable, max_issues=0
            )

        assert prompt is not None
        assert prompt.startswith("pylint found 1 issue across 1 rule\n\n")
        assert (
            "pylint found 1 issue with rule W0612 unused-variable (src: 1).\n" in prompt
        )
        assert stats is not None
        assert stats.startswith("pylint found 1 issue across 1 rule\n")
        assert "- W0612 unused-variable: 1 occurrence (src: 1)" in stats

    def test_known_code_header(self) -> None:
        """Known-code detail starts with count, symbol and split header."""
        messages = self._make_messages([("W0612", "unused-variable", "warning", 2)])
        mock_result = PylintResult(return_code=4, messages=messages)

        with patch(
            "mcp_tools_py.code_checker_pylint.reporting.get_pylint_results",
            return_value=mock_result,
        ):
            prompt, _ = get_pylint_prompt("/project", python_executable=sys.executable)

        assert prompt is not None
        assert (
            "pylint found 2 issues with rule W0612 unused-variable (src: 2).\n"
            in prompt
        )
        assert "use the variable or remove" in prompt

    def test_unknown_code_header(self) -> None:
        """Unknown-code detail has the header and keeps its instruction lines."""
        messages = self._make_messages([("X9999", "custom-check", "error", 2)])
        mock_result = PylintResult(return_code=4, messages=messages)

        with patch(
            "mcp_tools_py.code_checker_pylint.reporting.get_pylint_results",
            return_value=mock_result,
        ):
            prompt, _ = get_pylint_prompt("/project", python_executable=sys.executable)

        assert prompt is not None
        assert (
            "pylint found 2 issues with rule X9999 custom-check (src: 2).\n" in prompt
        )
        assert 'fix pylint code "X9999" (custom-check)' in prompt

    def test_command_line_path_counts_as_outside(self) -> None:
        """Pylint's 'Command line' pseudo-path counts as (outside)."""
        messages = self._make_messages([("E0015", "unrecognized-option", "error", 1)])
        messages[0] = messages[0]._replace(path="Command line")
        mock_result = PylintResult(return_code=4, messages=messages)

        with patch(
            "mcp_tools_py.code_checker_pylint.reporting.get_pylint_results",
            return_value=mock_result,
        ):
            prompt, _ = get_pylint_prompt(
                "/project", python_executable=sys.executable, max_issues=0
            )

        assert prompt is not None
        assert "- E0015 unrecognized-option: 1 occurrence ((outside): 1)" in prompt

    def test_max_issues_greater_than_types(self) -> None:
        """max_issues exceeds type count: all detailed, no summary, no hint."""
        messages = self._make_messages(
            [
                ("E0602", "undefined-variable", "error", 2),
                ("W0613", "unused-argument", "warning", 1),
            ]
        )
        mock_result = PylintResult(return_code=4, messages=messages)

        with patch(
            "mcp_tools_py.code_checker_pylint.reporting.get_pylint_results",
            return_value=mock_result,
        ):
            prompt, _ = get_pylint_prompt(
                "/project", python_executable=sys.executable, max_issues=5
            )

        assert prompt is not None
        # Both types should have detailed output
        assert "E0602" in prompt
        assert "W0613" in prompt
        # No summary section
        assert "additional rule" not in prompt
        # No hint
        assert "Use max_issues=" not in prompt

    def test_location_rows_capped(self) -> None:
        """Rule with 60 occurrences in 60 files: 10 rows, then the overflow count."""
        messages = self._make_messages(
            [
                ("W0613", "unused-argument", "warning", 60),
            ]
        )
        mock_result = PylintResult(return_code=4, messages=messages)

        with patch(
            "mcp_tools_py.code_checker_pylint.reporting.get_pylint_results",
            return_value=mock_result,
        ):
            prompt, _ = get_pylint_prompt(
                "/project", python_executable=sys.executable, max_issues=1
            )

        assert prompt is not None
        # Header count is the full count, not the capped one
        assert (
            "pylint found 60 issues with rule W0613 unused-argument (src: 60)."
            in prompt
        )
        rows = [line for line in prompt.splitlines() if line.startswith("- ")]
        assert len(rows) == LOCATIONS_PER_RULE
        assert prompt.endswith(
            f"... and 50 more locations in 50 more rows — {LOCATION_HINT}"
        )

    def test_error_raises(self) -> None:
        """A pylint run that failed raises ToolFailure with the error text."""
        mock_result = PylintResult(return_code=1, messages=[], error="Pylint timed out")
        with (
            patch(
                "mcp_tools_py.code_checker_pylint.reporting.get_pylint_results",
                return_value=mock_result,
            ),
            pytest.raises(ToolFailure) as exc_info,
        ):
            get_pylint_prompt("/project", python_executable=sys.executable)

        assert str(exc_info.value) == "Pylint analysis failed: Pylint timed out"


class TestGetPylintPromptWorkersNote:
    """The second element of get_pylint_prompt is the run's workers note."""

    @pytest.mark.parametrize(
        "messages", [[_make_message()], []], ids=["issues", "no-issues"]
    )
    def test_workers_note_returned(self, messages: list[PylintMessage]) -> None:
        """Issues and no-issues results both return the note."""
        note = "workers: 4 (auto, Windows, CPU load 48 %)"
        mock_result = PylintResult(
            return_code=4 if messages else 0,
            messages=messages,
            workers_note=note,
        )
        with patch(
            "mcp_tools_py.code_checker_pylint.reporting.get_pylint_results",
            return_value=mock_result,
        ):
            _, workers_note = get_pylint_prompt(
                "/project", python_executable=sys.executable
            )

        assert workers_note == note

    def test_workers_note_kept_in_failure(self) -> None:
        """A failed run raises with the workers note before the error text."""
        note = "workers: 4 (auto, Windows, CPU load 48 %)"
        mock_result = PylintResult(
            return_code=1, messages=[], error="Pylint timed out", workers_note=note
        )
        with (
            patch(
                "mcp_tools_py.code_checker_pylint.reporting.get_pylint_results",
                return_value=mock_result,
            ),
            pytest.raises(ToolFailure) as exc_info,
        ):
            get_pylint_prompt("/project", python_executable=sys.executable)

        assert str(exc_info.value) == (
            f"{note}\n\nPylint analysis failed: Pylint timed out"
        )

    def test_workers_note_none(self) -> None:
        """A result without a note returns None as the second element."""
        mock_result = PylintResult(return_code=0, messages=[])
        with patch(
            "mcp_tools_py.code_checker_pylint.reporting.get_pylint_results",
            return_value=mock_result,
        ):
            assert get_pylint_prompt("/project", python_executable=sys.executable) == (
                None,
                None,
            )
