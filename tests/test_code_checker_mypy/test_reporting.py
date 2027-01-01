"""Test mypy reporting functionality."""

import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from mcp_tools_py.code_checker_mypy.models import MypyMessage, MypyResult
from mcp_tools_py.code_checker_mypy.reporting import (
    MYPY_FAILURE_PREFIX,
    MYPY_SUCCESS_TEXT,
    create_mypy_prompt,
    get_mypy_prompt,
    run_signals,
)
from mcp_tools_py.utils.tool_wrapper import ToolFailure
from tests.conftest import make_command_result

HEADER = "Mypy found type issues that need attention:"
EARLY_STOP = "mypy exited with code 2, more errors may appear after these are fixed"
WARNING = "Warning from mypy: careful"


def _msg(
    file: str,
    line: int,
    code: str | None,
    severity: str = "error",
    message: str = "problem",
    hint: str | None = None,
) -> MypyMessage:
    return MypyMessage(
        file=file,
        line=line,
        column=1,
        severity=severity,
        message=message,
        code=code,
        hint=hint,
    )


def _mixed_result() -> MypyResult:
    """Three codes: arg-type x3 (src 2, tests 1), attr-defined x1, misc x1."""
    return MypyResult(
        return_code=1,
        messages=[
            _msg("tests/t.py", 3, "misc"),
            _msg("src/a.py", 1, "arg-type"),
            _msg("src/b.py", 2, "arg-type"),
            _msg("tests/t.py", 4, "arg-type"),
            _msg("src/a.py", 5, "attr-defined"),
        ],
    )


def test_create_mypy_prompt_no_messages() -> None:
    """Test prompt creation with no messages."""
    result = MypyResult(return_code=0, messages=[])
    prompt = create_mypy_prompt(result)

    assert prompt is None


def test_create_mypy_prompt_with_messages() -> None:
    """Default output: header, total line, every code detailed, footer."""
    prompt = create_mypy_prompt(_mixed_result())

    assert prompt is not None
    lines = prompt.splitlines()
    assert lines[0] == HEADER
    assert lines[2] == "mypy found 5 issues across 3 rules"
    assert "**Summary:**" not in prompt

    # Ordered by count descending, ties alphabetical
    arg = prompt.index("**arg-type (3 issues) (src: 2, tests: 1)**")
    attr = prompt.index("**attr-defined (1 issue) (src: 1)**")
    misc = prompt.index("**misc (1 issue) (tests: 1)**")
    assert arg < attr < misc

    assert "- src/a.py: 1 — problem" in prompt
    assert "To fix these issues:" in prompt


def test_create_mypy_prompt_code_none_grouped_as_other() -> None:
    """Messages without a code are grouped under ``other``."""
    result = MypyResult(return_code=1, messages=[_msg("main.py", 15, None)])
    prompt = create_mypy_prompt(result)

    assert prompt is not None
    assert "**other (1 issue) ((root): 1)**" in prompt


def test_create_mypy_prompt_many_messages_same_code() -> None:
    """Only the first ten location rows of a code are listed."""
    messages = [_msg(f"src/file{i}.py", i * 10, "type-error") for i in range(15)]

    result = MypyResult(return_code=1, messages=messages)
    prompt = create_mypy_prompt(result)

    assert prompt is not None
    assert "**type-error (15 issues) (src: 15)**" in prompt
    assert "- src/file0.py: 0 — problem" in prompt
    assert "- src/file9.py: 90 — problem" in prompt
    assert "src/file10.py" not in prompt
    assert "... and 5 more locations in 5 more rows" in prompt


def test_create_mypy_prompt_max_issues_one() -> None:
    """The top code is detailed; the rest get one summary line each."""
    prompt = create_mypy_prompt(_mixed_result(), max_issues=1)

    assert prompt is not None
    assert "**arg-type (3 issues) (src: 2, tests: 1)**" in prompt
    assert "**attr-defined" not in prompt
    assert "- attr-defined: 1 occurrence (src: 1)" in prompt
    assert "- misc: 1 occurrence (tests: 1)" in prompt
    assert "tests/t.py: 3" not in prompt


@pytest.mark.parametrize("max_issues", [0, -3])
def test_create_mypy_prompt_counts_only(max_issues: int) -> None:
    """max_issues <= 0 shows the total line and summary lines only."""
    result = _mixed_result()
    notes = [_msg("src/a.py", 9, "misc", severity="note", message="Revealed")]
    result = result._replace(messages=result.messages + notes)

    prompt = create_mypy_prompt(result, max_issues=max_issues)

    assert prompt is not None
    assert "mypy found 5 issues across 3 rules" in prompt
    assert "- arg-type: 3 occurrences (src: 2, tests: 1)" in prompt
    assert "- attr-defined: 1 occurrence (src: 1)" in prompt
    assert "- misc: 1 occurrence (tests: 1)" in prompt
    assert "**" not in prompt
    assert ".py:" not in prompt
    assert "Notes:" not in prompt


def test_create_mypy_prompt_hint_lines_indented() -> None:
    """Hint lines appear indented under their error."""
    result = MypyResult(
        return_code=1,
        messages=[_msg("src/a.py", 1, "arg-type", hint="hint one\nhint two")],
    )
    prompt = create_mypy_prompt(result)

    assert prompt is not None
    assert "- src/a.py: 1 — problem\n        hint one\n        hint two" in prompt


def test_create_mypy_prompt_notes_section_at_end() -> None:
    """Notes of undetailed codes go in one Notes section and are not counted."""
    result = MypyResult(
        return_code=1,
        messages=[
            _msg("src/a.py", 9, "misc", severity="note", message="Revealed A"),
            _msg("src/a.py", 1, "arg-type"),
            _msg(
                "src/b.py",
                2,
                "annotation-unchecked",
                severity="note",
                message="Revealed B",
            ),
        ],
    )
    prompt = create_mypy_prompt(result)

    assert prompt is not None
    assert "mypy found 1 issue across 1 rule" in prompt
    notes_at = prompt.index("Notes (2):")
    assert prompt.index("**arg-type") < notes_at
    assert prompt.index("- src/a.py: 9 — Revealed A") > notes_at
    assert prompt.index("- src/b.py: 2 — Revealed B") > notes_at
    assert notes_at < prompt.index("To fix these issues:")
    assert "**misc" not in prompt
    assert "**annotation-unchecked" not in prompt


def test_create_mypy_prompt_notes_only() -> None:
    """A notes-only run has no header and no footer."""
    result = MypyResult(
        return_code=0,
        messages=[
            _msg(
                "src/a.py",
                9,
                "misc",
                severity="note",
                message='Revealed type is "builtins.int"',
            )
        ],
    )

    assert create_mypy_prompt(result) == (
        "mypy found 0 issues across 0 rules\n"
        "\n"
        "Notes (1):\n"
        '- src/a.py: 9 — Revealed type is "builtins.int"'
    )
    assert create_mypy_prompt(result, max_issues=0) == (
        "mypy found 0 issues across 0 rules\n\nNotes (1): not shown with max_issues=0"
    )


def test_create_mypy_prompt_singular_total() -> None:
    """One issue in one rule uses singular words."""
    result = MypyResult(return_code=1, messages=[_msg("src/a.py", 1, "misc")])
    prompt = create_mypy_prompt(result)

    assert prompt is not None
    assert "mypy found 1 issue across 1 rule\n" in prompt


def test_create_mypy_prompt_execution_error() -> None:
    """Test prompt creation when there's an execution error."""
    # Test with an empty result (no messages)
    result = MypyResult(return_code=1, messages=[])
    prompt = create_mypy_prompt(result)
    assert prompt is None  # No messages means no prompt


def test_create_mypy_prompt_summary_statistics() -> None:
    """Warnings count as issues; the old Summary block is gone."""
    result = MypyResult(
        return_code=1,
        messages=[
            _msg("app.py", 10, "type"),
            _msg("app.py", 20, "type"),
            _msg("utils.py", 30, "import", severity="warning"),
        ],
    )
    prompt = create_mypy_prompt(result)

    assert prompt is not None
    assert "mypy found 3 issues across 2 rules" in prompt
    assert "**Summary:**" not in prompt
    assert "Notes:" not in prompt
    assert "**type (2 issues) ((root): 2)**" in prompt
    assert "**import (1 issue) ((root): 1)**" in prompt


def test_mypy_result_methods() -> None:
    """Test MypyResult helper methods."""
    messages = [
        MypyMessage(
            file="test.py",
            line=10,
            column=5,
            severity="error",
            message="Error 1",
            code="type",
        ),
        MypyMessage(
            file="test.py",
            line=20,
            column=5,
            severity="warning",
            message="Warning 1",
            code="unused",
        ),
        MypyMessage(
            file="test.py",
            line=30,
            column=5,
            severity="error",
            message="Error 2",
            code="type",
        ),
        MypyMessage(
            file="test.py",
            line=40,
            column=5,
            severity="note",
            message="Note 1",
            code="misc",
        ),
    ]

    result = MypyResult(return_code=1, messages=messages)

    # Test get_error_codes
    codes = result.get_error_codes()
    assert codes == {"type", "unused", "misc"}

    # Test get_messages_by_severity
    errors = result.get_messages_by_severity("error")
    assert len(errors) == 2
    assert all(msg.severity == "error" for msg in errors)

    warnings = result.get_messages_by_severity("warning")
    assert len(warnings) == 1
    assert warnings[0].message == "Warning 1"

    notes = result.get_messages_by_severity("note")
    assert len(notes) == 1
    assert notes[0].message == "Note 1"


@pytest.mark.parametrize("follow_imports", [None, "silent"])
def test_get_mypy_prompt_forwards_follow_imports_unchanged(
    tmp_path: Path, follow_imports: str | None
) -> None:
    """get_mypy_prompt passes follow_imports down without coercing None."""
    with patch("mcp_tools_py.code_checker_mypy.runners.execute_command") as mock_exec:
        mock_exec.return_value = make_command_result()
        get_mypy_prompt(
            str(tmp_path),
            python_executable=sys.executable,
            target_directories=["."],
            follow_imports=follow_imports,
        )

    command = mock_exec.call_args.kwargs["command"]
    if follow_imports is None:
        assert "--follow-imports" not in command
    else:
        assert command[command.index("--follow-imports") + 1] == follow_imports


def test_get_mypy_prompt_forwards_max_issues(tmp_path: Path) -> None:
    """get_mypy_prompt passes max_issues to create_mypy_prompt."""
    with (
        patch("mcp_tools_py.code_checker_mypy.runners.run_mypy_check") as mock_run,
        patch(
            "mcp_tools_py.code_checker_mypy.reporting.create_mypy_prompt"
        ) as mock_create,
    ):
        mock_run.return_value = MypyResult(return_code=0, messages=[])
        get_mypy_prompt(str(tmp_path), python_executable=sys.executable, max_issues=2)

    assert mock_create.call_args.kwargs["max_issues"] == 2


@pytest.mark.parametrize(
    ("return_code", "has_messages", "stderr", "expected"),
    [
        (0, False, None, []),
        (1, True, None, []),
        (2, True, None, [EARLY_STOP]),
        (1, True, "careful", [WARNING]),
        (0, False, "careful", [WARNING]),
        (2, True, "careful", [EARLY_STOP, WARNING]),
        (2, False, None, []),
    ],
)
def test_run_signals(
    return_code: int, has_messages: bool, stderr: str | None, expected: list[str]
) -> None:
    """Early-stop line first, then the warning; rc 2 needs messages."""
    messages = [_msg("src/a.py", 1, "misc")] if has_messages else []
    result = MypyResult(return_code=return_code, messages=messages, stderr=stderr)

    assert run_signals(result) == expected


def test_create_mypy_prompt_early_stop_comes_first() -> None:
    """An rc 2 report starts with the early-stop line, before the header."""
    result = MypyResult(return_code=2, messages=[_msg("src/a.py", 1, "misc")])
    prompt = create_mypy_prompt(result)

    assert prompt is not None
    lines = prompt.splitlines()
    assert lines[0] == EARLY_STOP
    assert lines[2] == HEADER


def test_create_mypy_prompt_shows_warning_with_issues() -> None:
    """An rc 1 report shows the stderr warning before the header."""
    result = MypyResult(
        return_code=1, messages=[_msg("src/a.py", 1, "misc")], stderr="careful"
    )
    prompt = create_mypy_prompt(result)

    assert prompt is not None
    lines = prompt.splitlines()
    assert lines[0] == WARNING
    assert lines[2] == HEADER


def test_create_mypy_prompt_shows_warning_with_notes_only() -> None:
    """A notes-only run shows the stderr warning."""
    result = MypyResult(
        return_code=0,
        messages=[_msg("src/a.py", 9, "misc", severity="note", message="Revealed")],
        stderr="careful",
    )

    assert create_mypy_prompt(result) == (
        f"{WARNING}\n"
        "\n"
        "mypy found 0 issues across 0 rules\n"
        "\n"
        "Notes (1):\n"
        "- src/a.py: 9 — Revealed"
    )


def test_create_mypy_prompt_signals_survive_counts_only() -> None:
    """Both signals appear at max_issues=0."""
    result = MypyResult(
        return_code=2, messages=[_msg("src/a.py", 1, "misc")], stderr="careful"
    )
    prompt = create_mypy_prompt(result, max_issues=0)

    assert prompt is not None
    lines = prompt.splitlines()
    assert lines[0] == EARLY_STOP
    assert lines[2] == WARNING


@pytest.mark.parametrize("severity", ["error", "note"])
def test_create_mypy_prompt_negative_line_prints_file_only(severity: str) -> None:
    """A file-level message has no line or column in its location."""
    result = MypyResult(
        return_code=2,
        messages=[_msg("f.py", -1, None, severity=severity, message="msg")],
    )
    prompt = create_mypy_prompt(result)

    assert prompt is not None
    assert "- f.py — msg" in prompt
    assert ":-1" not in prompt


def test_create_mypy_prompt_line_zero_keeps_location() -> None:
    """Line 0 is a real location, not a file-level message."""
    result = MypyResult(return_code=1, messages=[_msg("f.py", 0, "misc")])
    prompt = create_mypy_prompt(result)

    assert prompt is not None
    assert "- f.py: 0 — problem" in prompt


def _blocked_result(return_code: int = 2) -> MypyResult:
    """Three codes: arg-type x3, attr-defined x2, misc x1 with the last error."""
    return MypyResult(
        return_code=return_code,
        messages=[
            _msg("src/a.py", 1, "arg-type"),
            _msg("src/a.py", 2, "arg-type"),
            _msg("src/a.py", 3, "arg-type"),
            _msg("src/b.py", 4, "attr-defined"),
            _msg("src/b.py", 5, "attr-defined"),
            _msg("src/c.py", 6, "misc", message="blocker"),
        ],
    )


def test_create_mypy_prompt_rc2_details_last_error_group() -> None:
    """The last error's group is detailed without using the max_issues slot."""
    prompt = create_mypy_prompt(_blocked_result(), max_issues=1)

    assert prompt is not None
    assert "**arg-type (3 issues) (src: 3)**" in prompt
    assert "**misc (1 issue) (src: 1)**" in prompt
    assert "- src/c.py: 6 — blocker" in prompt
    assert "**attr-defined" not in prompt
    summary_at = prompt.index("- attr-defined: 2 occurrences (src: 2)")
    assert prompt.index("**arg-type") < prompt.index("**misc") < summary_at


def test_create_mypy_prompt_rc2_counts_only_details_last_error_group() -> None:
    """At max_issues=0 only the last error's group is detailed."""
    result = _blocked_result()
    notes = [_msg("src/a.py", 9, "misc", severity="note", message="Revealed")]
    result = result._replace(messages=result.messages + notes)

    prompt = create_mypy_prompt(result, max_issues=0)

    assert prompt is not None
    assert "**misc (1 issue) (src: 1)**" in prompt
    assert "- src/c.py: 6 — blocker" in prompt
    assert "- arg-type: 3 occurrences (src: 3)" in prompt
    assert "- attr-defined: 2 occurrences (src: 2)" in prompt
    assert "**arg-type" not in prompt
    assert "Notes:" not in prompt


def test_create_mypy_prompt_rc2_last_error_in_top_group_keeps_slot() -> None:
    """A last-error group that is also the top group leaves the slot free."""
    result = MypyResult(
        return_code=2,
        messages=[
            _msg("src/b.py", 4, "attr-defined"),
            _msg("src/b.py", 5, "attr-defined"),
            _msg("src/c.py", 6, "misc"),
            _msg("src/a.py", 1, "arg-type"),
            _msg("src/a.py", 2, "arg-type"),
            _msg("src/a.py", 3, "arg-type", message="blocker"),
        ],
    )
    prompt = create_mypy_prompt(result, max_issues=1)

    assert prompt is not None
    assert prompt.count("**arg-type (3 issues) (src: 3)**") == 1
    assert prompt.count("- src/a.py: 3 — blocker") == 1
    assert "**attr-defined (2 issues) (src: 2)**" in prompt
    assert "**misc" not in prompt
    assert "- misc: 1 occurrence (src: 1)" in prompt


@pytest.mark.parametrize("return_code", [1, 3])
def test_create_mypy_prompt_counts_only_without_rc2_has_no_detail(
    return_code: int,
) -> None:
    """Only rc 2 details the last error's group."""
    prompt = create_mypy_prompt(_blocked_result(return_code), max_issues=0)

    assert prompt is not None
    assert "- misc: 1 occurrence (src: 1)" in prompt
    assert "**" not in prompt
    assert ".py:" not in prompt


def test_create_mypy_prompt_rc2_lists_last_error_beyond_location_cap() -> None:
    """A last error beyond the row cap is listed first; the rest follow."""
    messages = [_msg(f"src/file{i}.py", i, "misc") for i in range(12)]
    prompt = create_mypy_prompt(MypyResult(return_code=2, messages=messages))

    assert prompt is not None
    assert "**misc (12 issues) (src: 12)**\n- src/file11.py: 11 — problem\n" in prompt
    assert "- src/file8.py: 8 — problem" in prompt
    assert "src/file9.py" not in prompt
    assert "... and 2 more locations in 2 more rows" in prompt


def test_create_mypy_prompt_rc1_does_not_list_last_error_beyond_cap() -> None:
    """Without rc 2 the location cap applies to the last error too."""
    messages = [_msg(f"src/file{i}.py", i, "misc") for i in range(12)]
    prompt = create_mypy_prompt(MypyResult(return_code=1, messages=messages))

    assert prompt is not None
    assert "src/file11.py" not in prompt
    assert "... and 2 more locations in 2 more rows" in prompt


@pytest.mark.parametrize("trailing_severity", ["note", "warning"])
def test_create_mypy_prompt_rc2_group_chosen_by_last_error(
    trailing_severity: str,
) -> None:
    """A trailing note or warning does not decide which group is detailed."""
    result = _blocked_result()
    trailing = _msg("src/d.py", 7, "unused", severity=trailing_severity)
    result = result._replace(messages=result.messages + [trailing])

    prompt = create_mypy_prompt(result, max_issues=0)

    assert prompt is not None
    assert "**misc (1 issue) (src: 1)**" in prompt
    assert "**unused" not in prompt


@pytest.mark.parametrize(
    ("return_code", "footer_expected"), [(1, True), (2, False), (3, True)]
)
def test_create_mypy_prompt_footer_depends_on_return_code(
    return_code: int, footer_expected: bool
) -> None:
    """Fix advice is left out of an rc 2 report."""
    prompt = create_mypy_prompt(_blocked_result(return_code))

    assert prompt is not None
    assert ("To fix these issues:" in prompt) is footer_expected


@pytest.mark.parametrize(
    ("return_code", "stderr", "expected"),
    [
        (0, "careful\n", f"{MYPY_SUCCESS_TEXT}\n\n{WARNING}"),
        (0, "", None),
    ],
)
def test_get_mypy_prompt_without_messages(
    tmp_path: Path, return_code: int, stderr: str, expected: str | None
) -> None:
    """A passing run with no messages gives success plus warning, or None."""
    with patch("mcp_tools_py.code_checker_mypy.runners.execute_command") as mock_exec:
        mock_exec.return_value = make_command_result(
            return_code=return_code, stderr=stderr
        )
        prompt = get_mypy_prompt(
            str(tmp_path), python_executable=sys.executable, target_directories=["."]
        )

    assert prompt == expected


def test_get_mypy_prompt_failed_run_raises(tmp_path: Path) -> None:
    """A run that exits 1 without messages raises ToolFailure."""
    with patch("mcp_tools_py.code_checker_mypy.runners.execute_command") as mock_exec:
        mock_exec.return_value = make_command_result(return_code=1, stderr="")
        with pytest.raises(ToolFailure) as exc_info:
            get_mypy_prompt(
                str(tmp_path),
                python_executable=sys.executable,
                target_directories=["."],
            )

    assert str(exc_info.value) == (
        f"{MYPY_FAILURE_PREFIX} mypy exited with code 1: no output"
    )
