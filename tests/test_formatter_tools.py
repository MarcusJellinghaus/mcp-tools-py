"""Tests for FormatterTools MCP tool registration and logic."""

from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from mcp.server.fastmcp.exceptions import ToolError

from mcp_tools_py.formatter.formatter_tools import FormatterTools, _format_results
from mcp_tools_py.formatter.models import FormatterResult
from mcp_tools_py.utils.mcp_protocols import GuardedMCP
from mcp_tools_py.utils.report_budget import GUARD_HINT, GUARD_LINES
from mcp_tools_py.utils.tool_context import ToolContext
from mcp_tools_py.utils.tool_wrapper import ToolFailure
from tests._tool_capture import capture_tools


@pytest.fixture(autouse=True)
def _declare_formatter(tool_context: ToolContext) -> None:
    """Declare black, so calls without `steps` resolve instead of erroring.

    Also creates the folders the tests name as `target_directories`.
    """
    (tool_context.project_dir / "pyproject.toml").write_text(
        '[tool.mcp-tools-py]\nformatter = "black"\n'
    )
    (tool_context.project_dir / "src").mkdir()
    (tool_context.project_dir / "tests").mkdir()


def _all_steps_ok_runner() -> MagicMock:
    """A runner mock that reports every requested step as clean."""
    return MagicMock(
        side_effect=lambda *args, **kwargs: {
            step: _make_formatter_result() for step in args[3]
        }
    )


def _capture_run_format_code(tool_context: ToolContext, guarded: bool = False) -> Any:
    """Register FormatterTools and capture the run_format_code function.

    With `guarded`, registration goes through GuardedMCP as in ToolServer.
    """
    mock_mcp = MagicMock()
    captured_fns = capture_tools(mock_mcp)
    FormatterTools(tool_context).register(
        GuardedMCP(mock_mcp, error_class=ToolError) if guarded else mock_mcp
    )
    return captured_fns["run_format_code"]


def _make_formatter_result(
    output: str = "output",
    success: bool = True,
    unparsable_files: list[str] | None = None,
) -> FormatterResult:
    return FormatterResult(
        output=output,
        success=success,
        files_changed=[],
        unparsable_files=list(unparsable_files or []),
    )


_RUNNER_PATCH = "mcp_tools_py.formatter.formatter_tools._run_format_code"


class TestRegistration:
    """Tests for tool registration."""

    def test_registers_one_tool(self, tool_context: ToolContext) -> None:
        """Verify mcp.tool() called exactly once."""
        mock_mcp = MagicMock()
        mock_decorator = MagicMock(side_effect=lambda fn: fn)
        mock_mcp.tool.return_value = mock_decorator

        FormatterTools(tool_context).register(mock_mcp)

        assert mock_mcp.tool.call_count == 1


class TestStepOrdering:
    """Tests for step selection and ordering."""

    def test_default_steps_isort_then_black(self, tool_context: ToolContext) -> None:
        """Call with no args, verify steps passed through to runner."""
        run_format = _capture_run_format_code(tool_context)

        mock_runner = MagicMock(
            return_value={
                "isort": _make_formatter_result(output="isort output"),
                "black": _make_formatter_result(output="black output"),
            }
        )

        with patch(_RUNNER_PATCH, mock_runner):
            result = run_format(target_directories=["src"])

        # Default steps=None passed through
        mock_runner.assert_called_once()
        assert "## isort" in result
        assert "## black" in result

    def test_custom_steps_order(self, tool_context: ToolContext) -> None:
        """Pass steps=["black"], verify only black in output."""
        run_format = _capture_run_format_code(tool_context)

        mock_runner = MagicMock(
            return_value={
                "black": _make_formatter_result(output="black output"),
            }
        )

        with patch(_RUNNER_PATCH, mock_runner):
            result = run_format(steps=["black"], target_directories=["src"])

        assert "## black" in result
        assert "## isort" not in result


class TestValidation:
    """Tests for input validation."""

    def test_runner_value_error_raises(self, tool_context: ToolContext) -> None:
        """Runner raises ValueError, the tool raises ToolFailure with its text."""
        run_format = _capture_run_format_code(tool_context)

        mock_runner = MagicMock(side_effect=ValueError("bad timeout"))

        with (
            patch(_RUNNER_PATCH, mock_runner),
            pytest.raises(ToolFailure, match="Error: bad timeout"),
        ):
            run_format(steps=["black"], target_directories=["src"])

    def test_unknown_step_reported_as_invalid_not_missing(
        self, tool_context: ToolContext
    ) -> None:
        """An unknown step is rejected before the availability check runs."""
        run_format = _capture_run_format_code(tool_context)

        mock_runner = MagicMock()

        with (
            patch(_RUNNER_PATCH, mock_runner),
            pytest.raises(ToolFailure) as excinfo,
        ):
            run_format(steps=["foo"], target_directories=["src"])

        mock_runner.assert_not_called()
        assert "Invalid formatter steps: ['foo']" in str(excinfo.value)
        assert "not available" not in str(excinfo.value)

    def test_empty_steps_raises(self, tool_context: ToolContext) -> None:
        """steps=[] is a caller error, not a request for the defaults."""
        run_format = _capture_run_format_code(tool_context)

        mock_runner = MagicMock()

        with (
            patch(_RUNNER_PATCH, mock_runner),
            pytest.raises(ToolFailure, match="^Error:"),
        ):
            run_format(steps=[], target_directories=["src"])

        mock_runner.assert_not_called()

    def test_missing_target_directory_raises(self, tool_context: ToolContext) -> None:
        """A named folder that does not exist is refused before any step runs."""
        run_format = _capture_run_format_code(tool_context)

        mock_runner = MagicMock()

        with (
            patch(_RUNNER_PATCH, mock_runner),
            pytest.raises(ToolFailure, match="target_directories not found: missing"),
        ):
            run_format(target_directories=["missing"])

        mock_runner.assert_not_called()

    def test_resolve_error_raises(self, tool_context: ToolContext) -> None:
        """A resolve error string from resolve_target_directories is raised."""
        run_format = _capture_run_format_code(tool_context)

        with (
            patch(
                "mcp_tools_py.formatter.formatter_tools.resolve_target_directories",
                return_value="Error: no folders",
            ),
            pytest.raises(ToolFailure, match="Error: no folders"),
        ):
            run_format()

    def test_failed_step_raises_with_progress_line(
        self, tool_context: ToolContext
    ) -> None:
        """A step that could not run raises with the report and progress line."""
        run_format = _capture_run_format_code(tool_context)
        timed_out = FormatterResult(
            output="black timed out after 5 seconds.",
            success=False,
            files_changed=[],
            failure="timed out after 5 seconds",
        )

        mock_runner = MagicMock(
            return_value={"isort": _make_formatter_result(), "black": timed_out}
        )

        with (
            patch(_RUNNER_PATCH, mock_runner),
            pytest.raises(ToolFailure) as excinfo,
        ):
            run_format(target_directories=["src"], check_only=True)

        message = str(excinfo.value)
        assert "## black\nblack timed out after 5 seconds." in message
        assert message.endswith(
            "Completed steps: isort. Failed: black. Not run: (none)."
        )


class TestTargetDirectories:
    """Tests for target directory resolution."""

    def test_target_directories_auto_detected(self, tool_context: ToolContext) -> None:
        """Mock resolve_target_directories, verify it's called when target_directories=None."""
        run_format = _capture_run_format_code(tool_context)

        mock_runner = MagicMock(
            return_value={
                "isort": _make_formatter_result(),
                "black": _make_formatter_result(),
            }
        )

        with (
            patch(
                "mcp_tools_py.formatter.formatter_tools.resolve_target_directories",
                return_value=["src"],
            ) as mock_resolve,
            patch(_RUNNER_PATCH, mock_runner),
        ):
            run_format()

        mock_resolve.assert_called_once_with(
            str(tool_context.project_dir), None, "formatter"
        )

    def test_target_directories_explicit(self, tool_context: ToolContext) -> None:
        """Pass explicit dirs, verify resolve_target_directories receives them."""
        run_format = _capture_run_format_code(tool_context)

        mock_runner = MagicMock(
            return_value={
                "isort": _make_formatter_result(),
                "black": _make_formatter_result(),
            }
        )

        with (
            patch(
                "mcp_tools_py.formatter.formatter_tools.resolve_target_directories",
                return_value=["src", "tests"],
            ) as mock_resolve,
            patch(_RUNNER_PATCH, mock_runner),
        ):
            run_format(target_directories=["src", "tests"])

        mock_resolve.assert_called_once_with(
            str(tool_context.project_dir), ["src", "tests"], "formatter"
        )


class TestCheckOnlyMode:
    """Tests for check_only behavior."""

    def test_check_only_runs_all_steps_despite_nonzero(
        self, tool_context: ToolContext
    ) -> None:
        """check_only with failures — both steps in output, no 'stopped' message."""
        run_format = _capture_run_format_code(tool_context)

        mock_runner = MagicMock(
            return_value={
                "isort": _make_formatter_result(
                    output="needs formatting", success=False
                ),
                "black": _make_formatter_result(
                    output="needs formatting", success=False
                ),
            }
        )

        with patch(_RUNNER_PATCH, mock_runner):
            result = run_format(target_directories=["src"], check_only=True)

        assert "## isort" in result
        assert "## black" in result
        assert "Formatting stopped" not in result

    def test_normal_mode_stops_on_first_failure(
        self, tool_context: ToolContext
    ) -> None:
        """isort fails in runner, only isort in results → stopped message."""
        run_format = _capture_run_format_code(tool_context)

        mock_runner = MagicMock(
            return_value={
                "isort": _make_formatter_result(output="error output", success=False),
            }
        )

        with (
            patch(_RUNNER_PATCH, mock_runner),
            pytest.raises(ToolFailure) as excinfo,
        ):
            run_format(target_directories=["src"])

        message = str(excinfo.value)
        assert "## isort" in message
        assert "Formatting stopped" in message
        assert "## black" not in message
        assert message.endswith(
            "Completed steps: isort. Failed: (none). Not run: black."
        )


class TestOutput:
    """Tests for output formatting."""

    def test_output_has_markdown_headers(self, tool_context: ToolContext) -> None:
        """Verify output contains ## isort and ## black."""
        run_format = _capture_run_format_code(tool_context)

        mock_runner = MagicMock(
            return_value={
                "isort": _make_formatter_result(output="some output"),
                "black": _make_formatter_result(output="some output"),
            }
        )

        with patch(_RUNNER_PATCH, mock_runner):
            result = run_format(target_directories=["src"])

        assert "## isort" in result
        assert "## black" in result

    def test_unparsable_files_rendered_above_raw_output(self) -> None:
        """11 unparsable paths — block, cap at 10, and remainder line."""
        paths = [f"src\\pkg\\module_{i}.py" for i in range(11)]
        results = {
            "isort": _make_formatter_result(
                output="raw isort output", unparsable_files=paths
            )
        }

        result = _format_results(results, ["isort"], check_only=True)

        assert result.startswith("## isort")
        assert "ERROR: isort could not read 11 file(s)" in result
        assert paths[0] in result
        assert paths[9] in result
        assert paths[10] not in result
        assert "... and 1 more" in result
        assert result.index(paths[0]) < result.index("raw isort output")

    def test_unparsable_block_wording_is_neutral(self) -> None:
        """A ruff syntax error is not described as a Windows limitation."""
        results = {
            "ruff_format": _make_formatter_result(
                success=False, unparsable_files=["src/bad.py"]
            )
        }

        result = _format_results(results, ["ruff_format"], check_only=True)

        assert "The formatter could not parse these files." in result
        assert "Known limitation" not in result

    def test_both_ruff_steps_with_unparsable_files_rendered(self) -> None:
        """A continued run shows both sections and no stop line."""
        results = {
            step: _make_formatter_result(
                output=f"{step} output", success=False, unparsable_files=["src/bad.py"]
            )
            for step in ("ruff_imports", "ruff_format")
        }

        result = _format_results(
            results, ["ruff_imports", "ruff_format"], check_only=False
        )

        assert "## ruff_imports" in result
        assert "## ruff_format" in result
        assert "ERROR: ruff_imports could not read 1 file(s)" in result
        assert "ERROR: ruff_format could not read 1 file(s)" in result
        assert "Formatting stopped" not in result

    def test_large_output_bounded_by_guard(self, tool_context: ToolContext) -> None:
        """1000 output lines reach the caller bounded by the global guard."""
        run_format = _capture_run_format_code(tool_context, guarded=True)
        big = "\n".join(f"would reformat src/m{i}.py" for i in range(1000))

        mock_runner = MagicMock(
            return_value={"black": _make_formatter_result(output=big, success=False)}
        )

        with patch(_RUNNER_PATCH, mock_runner):
            result = run_format(
                steps=["black"], target_directories=["src"], check_only=True
            )

        assert len(result.splitlines()) <= GUARD_LINES
        assert result.endswith(GUARD_HINT)


class TestTimeouts:
    """Tests for timeout resolution."""

    def test_resolved_timeouts_passed_to_runner(
        self, tool_context: ToolContext
    ) -> None:
        """Both black and isort budgets are resolved and forwarded."""
        run_format = _capture_run_format_code(tool_context)

        mock_runner = MagicMock(
            return_value={
                "isort": _make_formatter_result(),
                "black": _make_formatter_result(),
            }
        )

        with patch(_RUNNER_PATCH, mock_runner):
            run_format(target_directories=["src"])

        assert mock_runner.call_args[1]["timeouts"] == {"isort": 120, "black": 120}

    def test_ruff_step_timeouts_resolve_via_ruff(
        self, tool_context: ToolContext
    ) -> None:
        """Both ruff steps take the `ruff` tool's budget, keyed by step."""
        (tool_context.project_dir / "pyproject.toml").write_text(
            '[tool.mcp-tools-py]\nformatter = "ruff"\nruff-timeout = 45\n'
        )
        run_format = _capture_run_format_code(tool_context)

        mock_runner = _all_steps_ok_runner()

        with patch(_RUNNER_PATCH, mock_runner):
            run_format(target_directories=["src"])

        assert mock_runner.call_args[1]["timeouts"] == {
            "ruff_imports": 45,
            "ruff_format": 45,
        }

    def test_ruff_step_default_timeouts(self, tool_context: ToolContext) -> None:
        """Explicit ruff steps get the default `ruff` budget."""
        run_format = _capture_run_format_code(tool_context)

        mock_runner = _all_steps_ok_runner()

        with patch(_RUNNER_PATCH, mock_runner):
            run_format(
                steps=["ruff_imports", "ruff_format"], target_directories=["src"]
            )

        assert mock_runner.call_args[1]["timeouts"] == {
            "ruff_imports": 120,
            "ruff_format": 120,
        }


class TestToolAvailability:
    """Tests for tool availability checking."""

    def test_tool_unavailable_raises(self, tool_context: ToolContext) -> None:
        """black not available, verify error before runner is called."""
        run_format = _capture_run_format_code(tool_context)

        binary = tool_context.tool_environment.binary("black")
        assert binary is not None
        binary.unlink()

        mock_runner = MagicMock()

        with (
            patch(_RUNNER_PATCH, mock_runner),
            pytest.raises(ToolFailure, match="black is not available"),
        ):
            run_format(target_directories=["src"])

        # Runner should NOT have been called
        mock_runner.assert_not_called()

    def test_tool_unavailable_checked_before_paths(
        self, tool_context: ToolContext
    ) -> None:
        """A missing formatter is reported before a missing folder."""
        run_format = _capture_run_format_code(tool_context)

        binary = tool_context.tool_environment.binary("black")
        assert binary is not None
        binary.unlink()

        with pytest.raises(ToolFailure, match="black is not available"):
            run_format(target_directories=["missing"])

    def test_ruff_step_availability_checked_against_ruff(
        self, tool_context: ToolContext
    ) -> None:
        """A ruff step with no ruff binary names `ruff`, not the step."""
        run_format = _capture_run_format_code(tool_context)

        binary = tool_context.tool_environment.binary("ruff")
        assert binary is not None
        binary.unlink()

        mock_runner = MagicMock()

        with (
            patch(_RUNNER_PATCH, mock_runner),
            pytest.raises(ToolFailure, match="^Error: .*ruff is not available"),
        ):
            run_format(steps=["ruff_format"], target_directories=["src"])

        mock_runner.assert_not_called()

    def test_runner_gets_tool_environment(self, tool_context: ToolContext) -> None:
        """The runners invoke the environment availability was checked against."""
        run_format = _capture_run_format_code(tool_context)

        mock_runner = _all_steps_ok_runner()

        with patch(_RUNNER_PATCH, mock_runner):
            run_format(target_directories=["src"])

        assert mock_runner.call_args[1]["environment"] is tool_context.tool_environment


_CONFLICT_PATCH = "mcp_tools_py.formatter.formatter_tools.check_line_length_conflicts"


class TestLineLengthWarnings:
    """Tests for line-length conflict warning integration."""

    def test_line_length_warnings_prepended(self, tool_context: ToolContext) -> None:
        """Warnings from check_line_length_conflicts appear before formatter output."""
        run_format = _capture_run_format_code(tool_context)

        mock_runner = MagicMock(
            return_value={
                "isort": _make_formatter_result(output="isort output"),
                "black": _make_formatter_result(output="black output"),
            }
        )

        with (
            patch(_RUNNER_PATCH, mock_runner),
            patch(
                _CONFLICT_PATCH,
                return_value=[
                    "Line-length mismatch: black=88, isort=120. Formatting may be inconsistent."
                ],
            ),
        ):
            result = run_format(target_directories=["src"])

        # Warning should appear before formatter sections
        warning_pos = result.index("Line-length mismatch")
        isort_pos = result.index("## isort")
        assert warning_pos < isort_pos

    def test_no_line_length_warnings(self, tool_context: ToolContext) -> None:
        """No warnings → no extra text prepended."""
        run_format = _capture_run_format_code(tool_context)

        mock_runner = MagicMock(
            return_value={
                "isort": _make_formatter_result(output="isort output"),
                "black": _make_formatter_result(output="black output"),
            }
        )

        with (
            patch(_RUNNER_PATCH, mock_runner),
            patch(_CONFLICT_PATCH, return_value=[]),
        ):
            result = run_format(target_directories=["src"])

        assert "mismatch" not in result.lower()
        assert result.startswith("## isort")
