"""Tests for `test@quick`'s selection of registered `*integration` markers."""

import os
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

from mcp_coder_utils.toolkit import ActionRequest, ActionResult

from mcp_tools_py.code_checker_pytest.models import PytestReport, Summary
from mcp_tools_py.code_checker_pytest.verdict import RunStatus
from mcp_tools_py.toolkit import PythonToolkit
from mcp_tools_py.toolkit_pytest import collect_marks, diagnose_group
from mcp_tools_py.utils.python_environment import PythonEnvironment
from mcp_tools_py.utils.subprocess_runner import CommandResult
from mcp_tools_py.utils.tool_context import ToolContext
from tests._pytest_results import make_pytest_results
from tests.conftest import make_command_result

_SKIP_LINE = (
    "@pytest.mark.skip(reason=None): skip the given test function with an "
    "optional reason."
)
_XFAIL_LINE = (
    "@pytest.mark.xfail(condition, ..., *, reason=..., run=True, raises=None, "
    "strict=xfail_strict): mark the test function as an expected failure."
)


def _report() -> PytestReport:
    return PytestReport(
        created=0.0,
        duration=0.0,
        exitcode=0,
        root="",
        environment={},
        summary=Summary(collected=1, total=1, passed=1),
    )


def _passed_results() -> dict[str, Any]:
    return make_pytest_results(
        RunStatus.PASSED,
        test_results=_report(),
        summary_text="Collected 1 tests in 0.0 seconds",
    )


def _run_quick(
    tmp_path: Path, command_result: CommandResult
) -> tuple[ActionResult, MagicMock]:
    request = ActionRequest(
        action="test", depth="quick", project_dir=tmp_path, params={}
    )
    with (
        patch("mcp_tools_py.toolkit.execute_command", return_value=command_result),
        patch(
            "mcp_tools_py.toolkit.check_code_with_pytest",
            return_value=_passed_results(),
        ) as mock_pytest,
    ):
        result = PythonToolkit().run(request)
    return result, mock_pytest


def _stdout(*lines: str) -> str:
    return "\n\n".join(lines) + "\n"


class TestQuickMarkerSelection:
    """`quick` excludes every registered marker ending in `integration`."""

    def test_registered_integration_markers_are_excluded(self, tmp_path: Path) -> None:
        stdout = _stdout(
            "@pytest.mark.integration: needs external resources",
            "@pytest.mark.git_integration: desc",
            "@pytest.mark.slow: mentions @pytest.mark.llm_integration",
            _SKIP_LINE,
        )

        result, mock_pytest = _run_quick(tmp_path, make_command_result(stdout=stdout))

        assert result.status == "ok"
        assert mock_pytest.call_args.kwargs["markers"] == [
            "not integration",
            "not git_integration",
        ]

    def test_marker_with_arguments(self, tmp_path: Path) -> None:
        stdout = _stdout("@pytest.mark.llm_integration(model): runs an LLM", _SKIP_LINE)

        result, mock_pytest = _run_quick(tmp_path, make_command_result(stdout=stdout))

        assert result.status == "ok"
        assert mock_pytest.call_args.kwargs["markers"] == ["not llm_integration"]

    def test_none_registered_runs_unfiltered(self, tmp_path: Path) -> None:
        stdout = _stdout(_SKIP_LINE, _XFAIL_LINE)

        result, mock_pytest = _run_quick(tmp_path, make_command_result(stdout=stdout))

        assert result.status == "ok"
        assert mock_pytest.call_args.kwargs["markers"] is None

    def test_nonzero_exit_is_error(self, tmp_path: Path) -> None:
        stderr = "Traceback (most recent call last):\n  boom\nERROR: usage error\n"
        command_result = make_command_result(return_code=4, stderr=stderr)

        result, mock_pytest = _run_quick(tmp_path, command_result)

        assert result.status == "error"
        assert result.summary == (
            "pytest: Could not read the project's pytest markers: exit code 4"
            " - ERROR: usage error"
        )
        assert result.raw == (
            "Could not read the project's pytest markers: exit code 4\n"
            "Traceback (most recent call last):\n  boom\nERROR: usage error"
        )
        mock_pytest.assert_not_called()

    def test_exit_zero_without_marker_lines_is_error(self, tmp_path: Path) -> None:
        result, mock_pytest = _run_quick(
            tmp_path, make_command_result(return_code=0, stdout="garbage")
        )

        assert result.status == "error"
        assert result.summary == (
            "pytest: Could not read the project's pytest markers:"
            " no marker lines in the output."
        )
        mock_pytest.assert_not_called()

    def test_timeout_is_error(self, tmp_path: Path) -> None:
        result, mock_pytest = _run_quick(
            tmp_path, make_command_result(return_code=-1, timed_out=True)
        )

        assert result.status == "error"
        assert result.summary == (
            "pytest (marker read) timed out after 300 s (pytest default 300 s)"
        )
        assert "\n" not in result.summary
        assert result.raw == (
            "Could not read the project's pytest markers: timed out after 300 seconds."
        )
        mock_pytest.assert_not_called()

    def test_unattended_timeout_is_error(self, tmp_path: Path) -> None:
        request = ActionRequest(
            action="test", depth="unattended", project_dir=tmp_path, params={}
        )
        with (
            patch(
                "mcp_tools_py.toolkit.execute_command",
                return_value=make_command_result(return_code=-1, timed_out=True),
            ),
            patch("mcp_tools_py.toolkit_pytest.check_code_with_pytest") as mock_pytest,
        ):
            result = PythonToolkit().run(request)

        assert result.status == "error"
        assert result.summary == (
            "pytest (marker read) timed out after 1800 s (test default 1800 s)"
        )
        assert result.raw == (
            "Could not read the project's pytest markers: timed out after 1800 seconds."
        )
        mock_pytest.assert_not_called()


class TestMarkerReadPath:
    """The marker read gets the real run's venv_bin on PATH and rootdir."""

    def test_marker_read_passes_project_dir_as_rootdir(self, tmp_path: Path) -> None:
        request = ActionRequest(
            action="test", depth="quick", project_dir=tmp_path, params={}
        )
        with (
            patch(
                "mcp_tools_py.toolkit.execute_command",
                return_value=make_command_result(stdout=_stdout(_SKIP_LINE)),
            ) as mock_execute,
            patch(
                "mcp_tools_py.toolkit.check_code_with_pytest",
                return_value=_passed_results(),
            ) as mock_pytest,
        ):
            PythonToolkit().run(request)

        project_dir = mock_pytest.call_args.args[0]
        command = mock_execute.call_args.args[0]
        rootdir_index = command.index("--rootdir")
        assert command[rootdir_index + 1] == project_dir

    def test_marker_read_prepends_venv_bin_to_path(self, tmp_path: Path) -> None:
        request = ActionRequest(
            action="test", depth="quick", project_dir=tmp_path, params={}
        )
        with (
            patch(
                "mcp_tools_py.toolkit.execute_command",
                return_value=make_command_result(stdout=_stdout(_SKIP_LINE)),
            ) as mock_execute,
            patch(
                "mcp_tools_py.toolkit.check_code_with_pytest",
                return_value=_passed_results(),
            ) as mock_pytest,
        ):
            PythonToolkit().run(request)

        venv_bin = mock_pytest.call_args.kwargs["venv_bin"]
        path = mock_execute.call_args.kwargs["env"]["PATH"]
        assert path.split(os.pathsep)[0] == venv_bin


_EXCLUDED = ["not claude_cli_integration", "not llm_integration"]


class TestDiagnoseGroup:
    """`diagnose_group` names why an integration group selects no tests."""

    def test_no_carrier(self) -> None:
        marks = {"tests/test_a.py::test_x": ["git_integration"]}

        message = diagnose_group("abc", [], _EXCLUDED, marks)

        assert message == (
            'pytest marker "abc": registered, but no test uses it'
            " - remove it from the markers list"
        )

    def test_all_carriers_excluded(self) -> None:
        marks = {
            "tests/test_a.py::test_x": ["claude_cli_integration", "integration"],
            "tests/test_a.py::test_y": ["integration", "claude_cli_integration"],
        }

        message = diagnose_group("integration", [], _EXCLUDED, marks)

        assert message == (
            'pytest marker "integration": no tests selected - its 2 tests also'
            ' carry "claude_cli_integration" (excluded). Remove the marker or the'
            " second tag"
        )

    def test_all_carriers_ran_earlier(self) -> None:
        marks = {
            f"tests/test_a.py::test_{i}": ["abc", "git_integration"] for i in range(4)
        }

        message = diagnose_group("abc", ["git_integration"], _EXCLUDED, marks)

        assert message == (
            'pytest marker "abc": no tests selected - its 4 tests already run'
            ' in group "git_integration"'
        )

    def test_mixed_excluded_wins_per_test(self) -> None:
        marks = {
            "t::a": ["abc", "claude_cli_integration"],
            "t::b": ["abc", "claude_cli_integration", "git_integration"],
            "t::c": ["abc", "git_integration"],
            "t::d": ["abc", "git_integration"],
            "t::e": ["abc", "git_integration"],
        }

        message = diagnose_group("abc", ["git_integration"], _EXCLUDED, marks)

        assert message == (
            'pytest marker "abc": no tests selected - of its 5 tests, 2 also'
            ' carry "claude_cli_integration" (excluded), 3 already run in group'
            ' "git_integration"'
        )

    def test_selected_carrier_returns_none(self) -> None:
        marks = {
            "t::a": ["abc", "claude_cli_integration"],
            "t::b": ["abc"],
        }

        assert diagnose_group("abc", ["git_integration"], _EXCLUDED, marks) is None

    def test_single_excluded_carrier_is_singular(self) -> None:
        marks = {"t::a": ["abc", "claude_cli_integration"]}

        message = diagnose_group("abc", [], _EXCLUDED, marks)

        assert message is not None
        assert 'its 1 test also carries "claude_cli_integration" (excluded)' in (
            message
        )

    def test_several_excluded_markers_in_excluded_order(self) -> None:
        marks = {
            "t::a": ["abc", "llm_integration"],
            "t::b": ["abc", "claude_cli_integration"],
        }

        message = diagnose_group("abc", [], _EXCLUDED, marks)

        assert message is not None
        assert (
            'its 2 tests also carry "claude_cli_integration", "llm_integration"'
            " (excluded)"
        ) in message

    def test_several_earlier_groups(self) -> None:
        marks = {
            "t::a": ["abc", "llm2_integration"],
            "t::b": ["abc", "git_integration", "llm2_integration"],
        }

        message = diagnose_group(
            "abc", ["git_integration", "llm2_integration"], _EXCLUDED, marks
        )

        assert message == (
            'pytest marker "abc": no tests selected - its 2 tests already run'
            ' in groups "git_integration", "llm2_integration"'
        )


_MARKER_PROJECT_TOML = """\
[tool.pytest.ini_options]
markers = [
    "integration: needs external resources",
    "git_integration: needs git",
]
"""
_MARKED_TESTS = """\
import pytest


@pytest.mark.integration
def test_int():
    pass


@pytest.mark.git_integration
class TestGit:
    @pytest.mark.claude_cli_integration
    def test_both(self):
        pass


def test_plain():
    pass
"""
_MODULE_MARKED_TESTS = """\
import pytest

pytestmark = pytest.mark.integration


def test_module_marked():
    pass
"""
_MARKS_FAILED = "could not collect the tests' markers"


def _marker_project(tmp_path: Path) -> ToolContext:
    (tmp_path / "pyproject.toml").write_text(_MARKER_PROJECT_TOML, encoding="utf-8")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_x.py").write_text(_MARKED_TESTS, encoding="utf-8")
    (tmp_path / "tests" / "test_mod.py").write_text(
        _MODULE_MARKED_TESTS, encoding="utf-8"
    )
    return ToolContext(project_dir=tmp_path, environment=PythonEnvironment.resolve())


class TestCollectMarks:
    """`collect_marks` reads each selected test's marker names in one collection."""

    def test_real_run_returns_marked_tests_only(self, tmp_path: Path) -> None:
        context = _marker_project(tmp_path)

        marks = collect_marks(
            context, ["integration", "git_integration"], ["-o", "strict_markers=false"]
        )

        assert marks == {
            "tests/test_mod.py::test_module_marked": ["integration"],
            "tests/test_x.py::test_int": ["integration"],
            "tests/test_x.py::TestGit::test_both": [
                "claude_cli_integration",
                "git_integration",
            ],
        }

    def test_real_run_without_carriers_is_empty(self, tmp_path: Path) -> None:
        context = _marker_project(tmp_path)

        marks = collect_marks(context, ["nobody_integration"], [])

        assert marks == {}

    def test_failed_run_is_message(self, tmp_path: Path) -> None:
        context = ToolContext(
            project_dir=tmp_path, environment=PythonEnvironment.resolve()
        )
        with patch(
            "mcp_tools_py.toolkit_pytest.execute_command",
            return_value=make_command_result(
                return_code=2, stdout="E   ImportError: boom"
            ),
        ):
            marks = collect_marks(context, ["integration"], [])

        assert isinstance(marks, str)
        assert marks.startswith(_MARKS_FAILED)
        assert "ImportError: boom" in marks

    def test_timeout_is_message(self, tmp_path: Path) -> None:
        context = ToolContext(
            project_dir=tmp_path, environment=PythonEnvironment.resolve()
        )
        with patch(
            "mcp_tools_py.toolkit_pytest.execute_command",
            return_value=make_command_result(return_code=-1, timed_out=True),
        ):
            marks = collect_marks(context, ["integration"], [])

        assert marks == (
            "could not collect the tests' markers:"
            " timed out after 300 s (pytest default 300 s)"
        )


class TestQuickMarkerRealRun:
    """A real `quick` run against a project using --strict-markers."""

    def test_strict_marker_project_with_conftest_registration(
        self, tmp_path: Path
    ) -> None:
        (tmp_path / "pyproject.toml").write_text(
            '[tool.pytest.ini_options]\naddopts = "--strict-markers"\n'
        )
        (tmp_path / "conftest.py").write_text(
            "def pytest_configure(config):\n"
            '    config.addinivalue_line("markers", "llm_integration: real LLM")\n'
        )
        (tmp_path / "tests").mkdir()
        (tmp_path / "tests" / "test_mixed.py").write_text(
            "import pytest\n\n\n"
            "def test_ok():\n    assert True\n\n\n"
            "@pytest.mark.llm_integration\n"
            "def test_llm():\n    assert False\n"
        )
        request = ActionRequest(
            action="test", depth="quick", project_dir=tmp_path, params={}
        )

        result = PythonToolkit().run(request)

        assert result.status == "ok"
