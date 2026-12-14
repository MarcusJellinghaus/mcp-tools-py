"""Tests for timeouts and error summaries of PythonToolkit's `check` action."""

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import cast

import pytest
from mcp_coder_utils.toolkit import ActionRequest, ActionResult

from mcp_tools_py.code_checker_mypy.models import MypyResult
from mcp_tools_py.code_checker_pylint.models import PylintResult
from mcp_tools_py.toolkit import PythonToolkit
from mcp_tools_py.toolkit_checks import _CHECK_DEPTHS, _CHECK_RUNNERS
from mcp_tools_py.toolkit_summaries import timeout_text
from mcp_tools_py.utils.project_config import DEFAULT_CHECK_TIMEOUT, ToolName
from mcp_tools_py.utils.python_environment import PythonEnvironment
from mcp_tools_py.utils.tool_context import ToolContext
from tests.test_toolkit_check import (
    _CLEAN_SRC,
    _FULL_CLEAN_SUFFIX,
    _patch_full_depth_clean,
    _write_check_project,
)

_OTHER_FULL_TOOLS: tuple[ToolName, ...] = (
    "vulture",
    "lint-imports",
    "tach",
    "ruff",
    "bandit",
    "deptry",
)


def _record_timeouts(
    monkeypatch: pytest.MonkeyPatch, depth: str
) -> dict[str, list[int]]:
    """Replace each check runner at `depth` with a clean fake that records timeouts.

    Returns:
        Tool name to the timeouts it was run with, filled in as the check runs.
    """
    recorded: dict[str, list[int]] = {}

    def fake_mypy(*args: object, **kwargs: int) -> MypyResult:
        del args
        recorded.setdefault("mypy", []).append(kwargs["timeout_seconds"])
        return MypyResult(return_code=0, messages=[])

    def fake_pylint(*args: object, **kwargs: int) -> PylintResult:
        del args
        recorded.setdefault("pylint", []).append(kwargs["timeout_seconds"])
        return PylintResult(return_code=0, messages=[])

    monkeypatch.setattr("mcp_tools_py.toolkit_checks.run_mypy_check", fake_mypy)
    monkeypatch.setattr("mcp_tools_py.toolkit_checks.get_pylint_results", fake_pylint)

    def fake_runner(tool: ToolName) -> Callable[[ToolContext, str], ActionResult]:
        def run(context: ToolContext, run_depth: str) -> ActionResult:
            del run_depth
            recorded.setdefault(tool, []).append(context.resolve_timeout(tool))
            return ActionResult(status="ok", summary="")

        return run

    for tool in _CHECK_DEPTHS[depth]:
        if tool not in ("mypy", "pylint"):
            monkeypatch.setitem(_CHECK_RUNNERS, tool, fake_runner(cast(ToolName, tool)))
    monkeypatch.setattr(ToolContext, "is_tool_available", lambda self, tool_name: True)
    return recorded


def _run_check_at(tmp_path: Path, depth: str) -> None:
    request = ActionRequest(
        action="check", depth=depth, project_dir=tmp_path, params={}
    )
    PythonToolkit().run(request)


class TestRunCheckTimeout:
    """Subprocess timeouts `_run_check` gives each check tool."""

    @pytest.mark.parametrize("depth", ["quick", "standard", "full"])
    def test_default_is_600_for_mypy_and_pylint(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, depth: str
    ) -> None:
        _write_check_project(tmp_path, _CLEAN_SRC)
        recorded = _record_timeouts(monkeypatch, depth)

        _run_check_at(tmp_path, depth)

        assert recorded["mypy"] == [600]
        if depth == "full":
            assert recorded["pylint"] == [600]
        else:
            assert "pylint" not in recorded
            assert recorded["ruff"] == [DEFAULT_CHECK_TIMEOUT]

    def test_full_other_checks_keep_default_timeout(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _write_check_project(tmp_path, _CLEAN_SRC)
        recorded = _record_timeouts(monkeypatch, "full")

        _run_check_at(tmp_path, "full")

        for tool in _OTHER_FULL_TOOLS:
            assert recorded[tool] == [DEFAULT_CHECK_TIMEOUT]

    def test_project_tool_timeout_wins(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _write_check_project(tmp_path, _CLEAN_SRC)
        (tmp_path / "pyproject.toml").write_text(
            "[tool.mcp-tools-py]\npylint-timeout = 45\n"
        )
        recorded = _record_timeouts(monkeypatch, "full")

        _run_check_at(tmp_path, "full")

        assert recorded["pylint"] == [45]
        assert recorded["mypy"] == [600]

    def test_project_check_timeout_wins(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _write_check_project(tmp_path, _CLEAN_SRC)
        (tmp_path / "pyproject.toml").write_text(
            "[tool.mcp-tools-py]\ncheck-timeout = 30\n"
        )
        recorded = _record_timeouts(monkeypatch, "standard")

        _run_check_at(tmp_path, "standard")

        assert recorded["mypy"] == [30]
        assert recorded["ruff"] == [30]


def _timeout_context(tmp_path: Path, toolkit_default: int | None = None) -> ToolContext:
    """Build a context over `tmp_path` with the given toolkit default timeout.

    Returns:
        A ToolContext over the running interpreter.
    """
    context = ToolContext(project_dir=tmp_path, environment=PythonEnvironment.resolve())
    return replace(context, toolkit_default_timeout=toolkit_default)


class TestTimeoutText:
    """`timeout_text` names the limit and the setting it came from."""

    def test_check_default(self, tmp_path: Path) -> None:
        context = _timeout_context(tmp_path, 600)

        assert timeout_text(context, "mypy") == (
            "timed out after 600 s (check default 600 s)"
        )

    def test_built_in_check_default(self, tmp_path: Path) -> None:
        context = _timeout_context(tmp_path)

        assert timeout_text(context, "ruff") == "timed out after 120 s (default 120 s)"

    def test_built_in_pytest_default(self, tmp_path: Path) -> None:
        context = _timeout_context(tmp_path)

        assert timeout_text(context, "pytest") == (
            "timed out after 300 s (pytest default 300 s)"
        )

    def test_test_default(self, tmp_path: Path) -> None:
        context = _timeout_context(tmp_path, 1800)

        assert timeout_text(context, "pytest") == (
            "timed out after 1800 s (test default 1800 s)"
        )

    def test_pyproject_key_named_before_default(self, tmp_path: Path) -> None:
        (tmp_path / "pyproject.toml").write_text(
            "[tool.mcp-tools-py]\npylint-timeout = 300\n"
        )
        context = _timeout_context(tmp_path, 600)

        assert timeout_text(context, "pylint") == (
            "timed out after 300 s (pylint-timeout = 300 in pyproject.toml "
            "[tool.mcp-tools-py]; check default 600 s)"
        )


def _patch_mypy_clean(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "mcp_tools_py.toolkit_checks.run_mypy_check",
        lambda *args, **kwargs: MypyResult(return_code=0, messages=[]),
    )


def _patch_pylint(monkeypatch: pytest.MonkeyPatch, result: PylintResult) -> None:
    monkeypatch.setattr(
        "mcp_tools_py.toolkit_checks.get_pylint_results",
        lambda *args, **kwargs: result,
    )


class TestCheckErrorSummaries:
    """Error summaries of `check@*` are one line and name their tool."""

    def test_pylint_timeout_names_the_setting(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _write_check_project(tmp_path, _CLEAN_SRC)
        (tmp_path / "pyproject.toml").write_text(
            "[tool.mcp-tools-py]\npylint-timeout = 300\n"
        )
        _patch_full_depth_clean(monkeypatch)
        _patch_mypy_clean(monkeypatch)
        _patch_pylint(
            monkeypatch,
            PylintResult(1, [], error="timed out after 300 seconds", timed_out=True),
        )
        request = ActionRequest(
            action="check", depth="full", project_dir=tmp_path, params={}
        )

        result = PythonToolkit().run(request)

        assert result.status == "error"
        assert result.summary == (
            "mypy found no issues.; pylint timed out after 300 s (pylint-timeout "
            "= 300 in pyproject.toml [tool.mcp-tools-py]; check default 600 s)"
            + _FULL_CLEAN_SUFFIX
        )
        assert "\n" not in result.summary

    def test_multi_line_error_is_one_named_line(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _write_check_project(tmp_path, _CLEAN_SRC)
        _patch_full_depth_clean(monkeypatch)
        _patch_mypy_clean(monkeypatch)
        _patch_pylint(monkeypatch, PylintResult(1, [], error="line one\nline two"))
        request = ActionRequest(
            action="check", depth="full", project_dir=tmp_path, params={}
        )

        result = PythonToolkit().run(request)

        assert result.status == "error"
        assert result.summary == (
            "mypy found no issues.; pylint: line one line two" + _FULL_CLEAN_SUFFIX
        )
        assert result.raw == "line one\nline two"

    def test_error_already_naming_the_tool_is_unchanged(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _write_check_project(tmp_path, _CLEAN_SRC)
        _patch_full_depth_clean(monkeypatch)
        _patch_mypy_clean(monkeypatch)
        _patch_pylint(
            monkeypatch, PylintResult(1, [], error="Pylint exited with code 32")
        )
        request = ActionRequest(
            action="check", depth="full", project_dir=tmp_path, params={}
        )

        result = PythonToolkit().run(request)

        assert result.summary == (
            "mypy found no issues.; Pylint exited with code 32" + _FULL_CLEAN_SUFFIX
        )

    def test_deptry_without_source_dirs_has_no_argument_hint(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _write_check_project(tmp_path, _CLEAN_SRC)
        (tmp_path / "tests").mkdir()
        (tmp_path / "pyproject.toml").write_text(
            '[tool.setuptools.packages.find]\nwhere = ["."]\n\n'
            '[tool.pytest.ini_options]\ntestpaths = ["tests"]\n'
        )
        _patch_full_depth_clean(monkeypatch)
        _patch_mypy_clean(monkeypatch)
        _patch_pylint(monkeypatch, PylintResult(0, []))
        request = ActionRequest(
            action="check", depth="full", project_dir=tmp_path, params={}
        )

        result = PythonToolkit().run(request)

        assert result.status == "error"
        deptry_part = result.summary.split("; ")[-1]
        assert deptry_part.startswith("deptry: Error resolving source directories")
        assert "Pass target_directories" not in result.summary
