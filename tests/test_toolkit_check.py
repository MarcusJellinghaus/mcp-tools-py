"""Tests for PythonToolkit's `check` action, at each depth."""

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest
from mcp_coder_utils.toolkit import ActionRequest, ActionResult

from mcp_tools_py.code_checker_bandit.models import BanditMessage, BanditResult
from mcp_tools_py.code_checker_deptry.runners import DeptryMessage, DeptryResult
from mcp_tools_py.code_checker_lint_imports.runners import LintImportsReport
from mcp_tools_py.code_checker_mypy.models import MypyResult
from mcp_tools_py.code_checker_pylint.models import PylintResult
from mcp_tools_py.code_checker_tach.runners import TachResult
from mcp_tools_py.code_checker_vulture.runners import VultureResult
from mcp_tools_py.toolkit import PythonToolkit
from mcp_tools_py.toolkit_checks import _CHECK_RUNNERS, timeout_text
from mcp_tools_py.utils.project_config import DEFAULT_CHECK_TIMEOUT, ToolName
from mcp_tools_py.utils.python_environment import PythonEnvironment
from mcp_tools_py.utils.ruff_parsing import RuffMessage
from mcp_tools_py.utils.tool_context import ToolContext
from tests.conftest import make_command_result

_CLEAN_SRC = '''"""Module docstring."""


def add(a: int, b: int) -> int:
    """Add two numbers."""
    return a + b
'''
_MYPY_ERROR_SRC = '''"""Module docstring."""


def add(a: int, b: int) -> str:
    """Add two numbers."""
    return a + b
'''
_PYLINT_ISSUE_SRC = '''"""Module docstring."""

import os


def add(a: int, b: int) -> int:
    """Add two numbers."""
    return a + b
'''
_BOTH_ISSUES_SRC = '''"""Module docstring."""

import os


def add(a: int, b: int) -> str:
    """Add two numbers."""
    return a + b
'''


def _write_check_project(project_dir: Path, source: str) -> None:
    src_dir = project_dir / "src"
    src_dir.mkdir()
    (src_dir / "mod.py").write_text(source)


class TestRunCheck:
    """run() for the `check` action, at each depth."""

    def test_quick_clean_project_is_ok(self, tmp_path: Path) -> None:
        _write_check_project(tmp_path, _CLEAN_SRC)
        request = ActionRequest(
            action="check", depth="quick", project_dir=tmp_path, params={}
        )

        result = PythonToolkit().run(request)

        assert result.status == "ok"
        assert result.findings == []

    def test_quick_type_error_is_findings(self, tmp_path: Path) -> None:
        _write_check_project(tmp_path, _MYPY_ERROR_SRC)
        request = ActionRequest(
            action="check", depth="quick", project_dir=tmp_path, params={}
        )

        result = PythonToolkit().run(request)

        assert result.status == "findings"
        assert len(result.findings) == 1
        finding = result.findings[0]
        assert finding.key.count("|") == 2
        assert finding.path is not None and finding.path.endswith("mod.py")

    def test_standard_merges_mypy_clean_pylint_issue(self, tmp_path: Path) -> None:
        _write_check_project(tmp_path, _PYLINT_ISSUE_SRC)
        request = ActionRequest(
            action="check", depth="standard", project_dir=tmp_path, params={}
        )

        result = PythonToolkit().run(request)

        assert result.status == "findings"
        assert len(result.findings) == 1
        assert "W0611 (1 finding)" in result.fix_text
        assert "mod.py: 3 — " in result.fix_text

    def test_standard_both_tools_failing_concatenates_findings(
        self, tmp_path: Path
    ) -> None:
        _write_check_project(tmp_path, _BOTH_ISSUES_SRC)
        request = ActionRequest(
            action="check", depth="standard", project_dir=tmp_path, params={}
        )

        result = PythonToolkit().run(request)

        assert result.status == "findings"
        assert len(result.findings) == 2

    def test_unavailable_tool_short_circuits_before_running_anything(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _write_check_project(tmp_path, _CLEAN_SRC)
        calls: list[str] = []
        monkeypatch.setattr(
            "mcp_tools_py.toolkit_checks.run_mypy_check",
            lambda *args, **kwargs: calls.append("mypy"),
        )
        monkeypatch.setattr(
            "mcp_tools_py.toolkit_checks.get_pylint_results",
            lambda *args, **kwargs: calls.append("pylint"),
        )
        monkeypatch.setattr(
            ToolContext,
            "is_tool_available",
            lambda self, tool_name: tool_name != "pylint",
        )
        request = ActionRequest(
            action="check", depth="standard", project_dir=tmp_path, params={}
        )

        result = PythonToolkit().run(request)

        assert result.status == "error"
        assert calls == []


def _patch_execute_command_clean(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_execute_command(command: list[str], **kwargs: object) -> object:
        del command, kwargs
        return make_command_result(return_code=0, stdout="[]")  # ruff

    monkeypatch.setattr(
        "mcp_tools_py.toolkit_checks.execute_command", fake_execute_command
    )


def _patch_full_depth_clean(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make every `check@full` tool other than mypy/pylint report clean."""
    monkeypatch.setattr(
        "mcp_tools_py.toolkit_checks.run_vulture_check",
        lambda *args, **kwargs: VultureResult(error=None, messages=[], unparsed=[]),
    )
    monkeypatch.setattr(
        "mcp_tools_py.toolkit_checks.lint_imports_report",
        lambda *args, **kwargs: LintImportsReport(
            "=== PASSED ===\nContracts: 0 kept, 0 broken"
        ),
    )
    monkeypatch.setattr(
        "mcp_tools_py.toolkit_checks.run_tach_check",
        lambda *args, **kwargs: TachResult(None, 0, [], None),
    )
    _patch_execute_command_clean(monkeypatch)
    monkeypatch.setattr(
        "mcp_tools_py.toolkit_checks.parse_ruff_json_output",
        lambda *args, **kwargs: ([], None),
    )
    monkeypatch.setattr(
        "mcp_tools_py.toolkit_checks.run_bandit_check_impl",
        lambda *args, **kwargs: BanditResult(
            return_code=0, messages=[], errors=[], error=None
        ),
    )
    monkeypatch.setattr(
        "mcp_tools_py.toolkit_checks.run_deptry_check_impl",
        lambda *args, **kwargs: DeptryResult(return_code=0, messages=[]),
    )


def _deptry_message(module: str) -> DeptryMessage:
    return DeptryMessage(
        code="DEP002",
        message=f"'{module}' defined as a dependency but not used in the codebase",
        module=module,
        file="pyproject.toml",
        line=None,
        column=None,
    )


_RUFF_FINDING = RuffMessage(
    code="F401",
    message="'os' imported but unused",
    filename="mod.py",
    line=1,
    column=1,
    end_line=1,
    end_column=9,
    url="",
    fixable=True,
    noqa_row=1,
)
_BANDIT_FINDING = BanditMessage(
    test_id="B102",
    test_name="exec_used",
    issue_severity="MEDIUM",
    issue_confidence="HIGH",
    issue_text="Use of exec detected.",
    filename="mod.py",
    line_number=3,
    more_info="",
    cwe_id=78,
    cwe_link="",
)
_CWD_INFO = (
    "[Info: not added to PYTHONPATH, already lint-imports' working "
    "directory: {} — the package is importable from there without it]"
)


class TestRunCheckFull:
    """run() for the `check` action at the `full` depth."""

    def test_clean_project_is_ok(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _write_check_project(tmp_path, _CLEAN_SRC)
        _patch_full_depth_clean(monkeypatch)
        request = ActionRequest(
            action="check", depth="full", project_dir=tmp_path, params={}
        )

        result = PythonToolkit().run(request)

        assert result.status == "ok"
        assert result.findings == []

    def test_lint_imports_broken_is_degraded_finding(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _write_check_project(tmp_path, _CLEAN_SRC)
        _patch_full_depth_clean(monkeypatch)
        monkeypatch.setattr(
            "mcp_tools_py.toolkit_checks.lint_imports_report",
            lambda *args, **kwargs: LintImportsReport(
                "=== BROKEN: 1 of 2 contracts failed ===\n"
                "Contracts: 1 kept, 1 broken\n"
                "Broken contracts:\n  - Layered Architecture\n"
            ),
        )
        request = ActionRequest(
            action="check", depth="full", project_dir=tmp_path, params={}
        )

        result = PythonToolkit().run(request)

        assert result.status == "findings"
        assert len(result.findings) == 1
        assert result.findings[0].key == "lint-imports|full"
        assert "BROKEN" in result.findings[0].message

    def test_lint_imports_config_error_is_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _write_check_project(tmp_path, _CLEAN_SRC)
        _patch_full_depth_clean(monkeypatch)
        report = (
            "=== ERROR: lint-imports output could not be parsed ===\n"
            "\n"
            "Traceback (most recent call last):\n"
            "ValueError: bad config"
        )
        monkeypatch.setattr(
            "mcp_tools_py.toolkit_checks.lint_imports_report",
            lambda *args, **kwargs: LintImportsReport(report),
        )
        request = ActionRequest(
            action="check", depth="full", project_dir=tmp_path, params={}
        )

        result = PythonToolkit().run(request)

        assert result.status == "error"
        assert (
            "lint-imports: ERROR: lint-imports output could not be parsed"
            in result.summary.split("; ")
        )
        assert report in result.raw

    def test_lint_imports_timeout_names_the_limit(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _write_check_project(tmp_path, _CLEAN_SRC)
        _patch_full_depth_clean(monkeypatch)
        report = "=== ERROR: lint-imports timed out after 120 seconds ==="
        monkeypatch.setattr(
            "mcp_tools_py.toolkit_checks.lint_imports_report",
            lambda *args, **kwargs: LintImportsReport(report, timed_out=True),
        )
        request = ActionRequest(
            action="check", depth="full", project_dir=tmp_path, params={}
        )

        result = PythonToolkit().run(request)

        assert result.status == "error"
        assert (
            "lint-imports timed out after 120 s (default 120 s)"
            in result.summary.split("; ")
        )
        assert report in result.raw

    @pytest.mark.parametrize(
        ("report", "expected_status"),
        [
            (
                _CWD_INFO.format("/work/repo")
                + "\n=== BROKEN: 1 of 2 contracts failed ===\n"
                "Contracts: 1 kept, 1 broken\nBroken contracts:\n"
                "  - Layered Architecture\n",
                "findings",
            ),
            (
                _CWD_INFO.format("/work/repo")
                + "\n=== ERROR: lint-imports output could not be parsed ===\n",
                "error",
            ),
            (
                _CWD_INFO.format("/work/repo")
                + "\n=== PASSED ===\nContracts: 2 kept, 0 broken\n",
                "ok",
            ),
            (
                _CWD_INFO.format("/work/BROKEN_repo")
                + "\n=== PASSED ===\nContracts: 2 kept, 0 broken\n",
                "ok",
            ),
            (
                _CWD_INFO.format("/work/ERROR_repo")
                + "\n=== PASSED ===\nContracts: 2 kept, 0 broken\n",
                "ok",
            ),
        ],
        ids=[
            "info-broken",
            "info-error",
            "info-passed",
            "broken-in-path",
            "error-in-path",
        ],
    )
    def test_lint_imports_state_header_follows_info_lines(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        report: str,
        expected_status: str,
    ) -> None:
        _write_check_project(tmp_path, _CLEAN_SRC)
        _patch_full_depth_clean(monkeypatch)
        monkeypatch.setattr(
            "mcp_tools_py.toolkit_checks.lint_imports_report",
            lambda *args, **kwargs: LintImportsReport(report),
        )
        request = ActionRequest(
            action="check", depth="full", project_dir=tmp_path, params={}
        )

        result = PythonToolkit().run(request)

        assert result.status == expected_status

    def test_ruff_violation_is_finding_per_message(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _write_check_project(tmp_path, _CLEAN_SRC)
        _patch_full_depth_clean(monkeypatch)
        monkeypatch.setattr(
            "mcp_tools_py.toolkit_checks.parse_ruff_json_output",
            lambda *args, **kwargs: ([_RUFF_FINDING], None),
        )
        request = ActionRequest(
            action="check", depth="full", project_dir=tmp_path, params={}
        )

        result = PythonToolkit().run(request)

        assert result.status == "findings"
        assert len(result.findings) == 1
        finding = result.findings[0]
        assert finding.key == "mod.py|F401|'os' imported but unused"
        assert finding.path == "mod.py"
        assert finding.rule == "F401"
        assert result.fix_text.splitlines() == [
            "F401 (1 finding) ((root): 1)",
            "- mod.py: 1 — 'os' imported but unused",
        ]

    def test_bandit_finding_is_finding_per_message(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _write_check_project(tmp_path, _CLEAN_SRC)
        _patch_full_depth_clean(monkeypatch)
        monkeypatch.setattr(
            "mcp_tools_py.toolkit_checks.run_bandit_check_impl",
            lambda *args, **kwargs: BanditResult(
                return_code=1, messages=[_BANDIT_FINDING], errors=[], error=None
            ),
        )
        request = ActionRequest(
            action="check", depth="full", project_dir=tmp_path, params={}
        )

        result = PythonToolkit().run(request)

        assert result.status == "findings"
        assert len(result.findings) == 1
        finding = result.findings[0]
        assert finding.key == "mod.py|B102|Use of exec detected."
        assert finding.path == "mod.py"
        assert finding.rule == "B102"
        assert finding.severity == "MEDIUM"
        assert result.fix_text.splitlines() == [
            "B102 (1 finding) ((root): 1)",
            "- mod.py: 3 — Use of exec detected.",
        ]

    def test_deptry_findings_have_one_key_per_module(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _write_check_project(tmp_path, _CLEAN_SRC)
        _patch_full_depth_clean(monkeypatch)
        monkeypatch.setattr(
            "mcp_tools_py.toolkit_checks.run_deptry_check_impl",
            lambda *args, **kwargs: DeptryResult(
                return_code=1,
                messages=[_deptry_message("requests"), _deptry_message("click")],
            ),
        )
        request = ActionRequest(
            action="check", depth="full", project_dir=tmp_path, params={}
        )

        result = PythonToolkit().run(request)

        assert result.status == "findings"
        assert [finding.key for finding in result.findings] == [
            "pyproject.toml|DEP002|requests",
            "pyproject.toml|DEP002|click",
        ]
        assert result.findings[0].path == "pyproject.toml"
        assert result.findings[0].rule == "DEP002"
        assert "DEP002 (2 findings) ((root): 2)" in result.fix_text
        assert "- pyproject.toml — 'requests'" in result.fix_text

    def test_deptry_finding_with_line_shows_it(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _write_check_project(tmp_path, _CLEAN_SRC)
        _patch_full_depth_clean(monkeypatch)
        message = _deptry_message("requests")._replace(
            code="DEP001", file="src/mod.py", line=4
        )
        monkeypatch.setattr(
            "mcp_tools_py.toolkit_checks.run_deptry_check_impl",
            lambda *args, **kwargs: DeptryResult(return_code=1, messages=[message]),
        )
        request = ActionRequest(
            action="check", depth="full", project_dir=tmp_path, params={}
        )

        result = PythonToolkit().run(request)

        assert result.status == "findings"
        assert "DEP001 (1 finding) (src: 1)" in result.fix_text
        assert "- src/mod.py: 4 — " in result.fix_text

    def test_deptry_error_is_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _write_check_project(tmp_path, _CLEAN_SRC)
        _patch_full_depth_clean(monkeypatch)
        monkeypatch.setattr(
            "mcp_tools_py.toolkit_checks.run_deptry_check_impl",
            lambda *args, **kwargs: DeptryResult(
                return_code=2, messages=[], error="deptry exited with code 2"
            ),
        )
        request = ActionRequest(
            action="check", depth="full", project_dir=tmp_path, params={}
        )

        result = PythonToolkit().run(request)

        assert result.status == "error"

    def test_deptry_targets_exclude_tests(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _write_check_project(tmp_path, _CLEAN_SRC)
        (tmp_path / "tests").mkdir()
        _patch_full_depth_clean(monkeypatch)
        captured: list[list[str]] = []

        def fake_deptry(
            python_executable: str,
            project_dir: str,
            target_directories: list[str],
            **kwargs: object,
        ) -> DeptryResult:
            del python_executable, project_dir, kwargs
            captured.append(target_directories)
            return DeptryResult(return_code=0, messages=[])

        monkeypatch.setattr(
            "mcp_tools_py.toolkit_checks.run_deptry_check_impl", fake_deptry
        )
        request = ActionRequest(
            action="check", depth="full", project_dir=tmp_path, params={}
        )

        PythonToolkit().run(request)

        assert captured == [["src"]]

    def test_deptry_unavailable_is_error_and_runs_nothing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _write_check_project(tmp_path, _CLEAN_SRC)
        calls: list[str] = []
        monkeypatch.setattr(
            "mcp_tools_py.toolkit_checks.run_mypy_check",
            lambda *args, **kwargs: calls.append("mypy"),
        )
        monkeypatch.setattr(
            "mcp_tools_py.toolkit_checks.run_deptry_check_impl",
            lambda *args, **kwargs: calls.append("deptry"),
        )
        monkeypatch.setattr(
            ToolContext,
            "is_tool_available",
            lambda self, tool_name: tool_name != "deptry",
        )
        request = ActionRequest(
            action="check", depth="full", project_dir=tmp_path, params={}
        )

        result = PythonToolkit().run(request)

        assert result.status == "error"
        assert calls == []

    def test_deptry_not_run_at_standard_depth(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _write_check_project(tmp_path, _CLEAN_SRC)
        calls: list[str] = []
        monkeypatch.setattr(
            "mcp_tools_py.toolkit_checks.run_deptry_check_impl",
            lambda *args, **kwargs: calls.append("deptry"),
        )
        request = ActionRequest(
            action="check", depth="standard", project_dir=tmp_path, params={}
        )

        result = PythonToolkit().run(request)

        assert result.status == "ok"
        assert calls == []

    def test_unavailable_tool_short_circuits_before_running_anything(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _write_check_project(tmp_path, _CLEAN_SRC)
        calls: list[str] = []
        monkeypatch.setattr(
            "mcp_tools_py.toolkit_checks.run_mypy_check",
            lambda *args, **kwargs: calls.append("mypy"),
        )
        monkeypatch.setattr(
            "mcp_tools_py.toolkit_checks.get_pylint_results",
            lambda *args, **kwargs: calls.append("pylint"),
        )
        monkeypatch.setattr(
            "mcp_tools_py.toolkit_checks.run_vulture_check",
            lambda *args, **kwargs: calls.append("vulture"),
        )
        monkeypatch.setattr(
            "mcp_tools_py.toolkit_checks.lint_imports_report",
            lambda *args, **kwargs: calls.append("lint-imports"),
        )
        monkeypatch.setattr(
            "mcp_tools_py.toolkit_checks.execute_command",
            lambda *args, **kwargs: calls.append("execute_command"),
        )
        monkeypatch.setattr(
            "mcp_tools_py.toolkit_checks.parse_ruff_json_output",
            lambda *args, **kwargs: calls.append("parse_ruff"),
        )
        monkeypatch.setattr(
            "mcp_tools_py.toolkit_checks.run_bandit_check_impl",
            lambda *args, **kwargs: calls.append("bandit"),
        )
        monkeypatch.setattr(
            "mcp_tools_py.toolkit_checks.run_deptry_check_impl",
            lambda *args, **kwargs: calls.append("deptry"),
        )
        monkeypatch.setattr(
            ToolContext,
            "is_tool_available",
            lambda self, tool_name: tool_name != "bandit",
        )
        request = ActionRequest(
            action="check", depth="full", project_dir=tmp_path, params={}
        )

        result = PythonToolkit().run(request)

        assert result.status == "error"
        assert calls == []

    def test_merges_findings_from_two_different_tools(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _write_check_project(tmp_path, _MYPY_ERROR_SRC)
        _patch_full_depth_clean(monkeypatch)
        monkeypatch.setattr(
            "mcp_tools_py.toolkit_checks.parse_ruff_json_output",
            lambda *args, **kwargs: ([_RUFF_FINDING], None),
        )
        request = ActionRequest(
            action="check", depth="full", project_dir=tmp_path, params={}
        )

        result = PythonToolkit().run(request)

        assert result.status == "findings"
        assert len(result.findings) == 2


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

    if depth == "full":
        for tool in _OTHER_FULL_TOOLS:
            monkeypatch.setitem(_CHECK_RUNNERS, tool, fake_runner(tool))
        monkeypatch.setattr(
            ToolContext, "is_tool_available", lambda self, tool_name: True
        )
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
        if depth != "quick":
            assert recorded["pylint"] == [600]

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
        recorded = _record_timeouts(monkeypatch, "standard")

        _run_check_at(tmp_path, "standard")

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

        assert recorded["pylint"] == [30]
        assert recorded["mypy"] == [30]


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
        _patch_mypy_clean(monkeypatch)
        _patch_pylint(
            monkeypatch,
            PylintResult(1, [], error="timed out after 300 seconds", timed_out=True),
        )
        request = ActionRequest(
            action="check", depth="standard", project_dir=tmp_path, params={}
        )

        result = PythonToolkit().run(request)

        assert result.status == "error"
        assert result.summary == (
            "mypy found no issues.; pylint timed out after 300 s (pylint-timeout "
            "= 300 in pyproject.toml [tool.mcp-tools-py]; check default 600 s)"
        )
        assert "\n" not in result.summary

    def test_multi_line_error_is_one_named_line(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _write_check_project(tmp_path, _CLEAN_SRC)
        _patch_mypy_clean(monkeypatch)
        _patch_pylint(monkeypatch, PylintResult(1, [], error="line one\nline two"))
        request = ActionRequest(
            action="check", depth="standard", project_dir=tmp_path, params={}
        )

        result = PythonToolkit().run(request)

        assert result.status == "error"
        assert result.summary == "mypy found no issues.; pylint: line one line two"
        assert result.raw == "line one\nline two"

    def test_error_already_naming_the_tool_is_unchanged(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _write_check_project(tmp_path, _CLEAN_SRC)
        _patch_mypy_clean(monkeypatch)
        _patch_pylint(
            monkeypatch, PylintResult(1, [], error="Pylint exited with code 32")
        )
        request = ActionRequest(
            action="check", depth="standard", project_dir=tmp_path, params={}
        )

        result = PythonToolkit().run(request)

        assert result.summary == "mypy found no issues.; Pylint exited with code 32"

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
