"""Tests for code_checker_ruff.runners module."""

import json
import os
from typing import Any
from unittest.mock import patch

import pytest

from mcp_tools_py.code_checker_ruff.runners import (
    _STATISTICS_ERROR,
    build_ruff_command,
    run_ruff_check_impl,
    run_ruff_fix_impl,
)
from mcp_tools_py.utils.tool_wrapper import ToolFailure
from tests.conftest import make_command_result

MODULE_PATH = "mcp_tools_py.code_checker_ruff.runners"


def _make_ruff_json(violations: list[dict[str, Any]]) -> str:
    """Build ruff JSON output from simplified violation dicts."""
    items = []
    for v in violations:
        items.append(
            {
                "code": v.get("code", "E501"),
                "message": v.get("message", "Line too long"),
                "filename": v.get("filename", "/project/src/foo.py"),
                "url": v.get("url", "https://docs.astral.sh/ruff/rules/E501"),
                "fix": v.get("fix"),
                "noqa_row": v.get("noqa_row", 10),
                "location": {"row": v.get("line", 10), "column": v.get("col", 1)},
                "end_location": {
                    "row": v.get("end_line", 10),
                    "column": v.get("end_col", 80),
                },
            }
        )
    return json.dumps(items)


_FIXABLE_JSON = _make_ruff_json(
    [
        {
            "code": "F401",
            "message": "Unused import",
            "filename": "/project/src/a.py",
            "fix": {"applicability": "safe", "edits": []},
        },
    ]
)
# The relative path `parse_ruff_json_output` gives /project/src/a.py.
_A_PY = os.path.join("src", "a.py")


class TestBuildRuffCommand:
    """Tests for build_ruff_command."""

    def test_basic(self) -> None:
        cmd = build_ruff_command("/usr/bin/ruff", ["src"])
        assert cmd == [
            "/usr/bin/ruff",
            "check",
            "--output-format",
            "json",
            "--no-fix",
            "--no-fix-only",
            "src",
        ]

    def test_overrides_after_extra_args(self) -> None:
        cmd = build_ruff_command("/usr/bin/ruff", ["src"], extra_args=["--fix"])
        assert cmd[-4:] == ["--fix", "--no-fix", "--no-fix-only", "src"]

    def test_fix_appends_no_fix_only(self) -> None:
        cmd = build_ruff_command("/usr/bin/ruff", ["src"], fix=True)
        assert cmd[-2:] == ["--no-fix-only", "src"]
        assert "--no-fix" not in cmd

    def test_with_select(self) -> None:
        cmd = build_ruff_command("/usr/bin/ruff", ["src"], select=["D", "DOC"])
        assert "--select" in cmd
        idx = cmd.index("--select")
        assert cmd[idx + 1] == "D,DOC"

    def test_with_extra_args(self) -> None:
        cmd = build_ruff_command(
            "/usr/bin/ruff",
            ["src"],
            extra_args=["--preview"],
        )
        assert "--preview" in cmd

    def test_with_fix(self) -> None:
        cmd = build_ruff_command("/usr/bin/ruff", ["src"], fix=True)
        assert cmd[1] == "check"
        assert "--fix" in cmd

    def test_multiple_directories(self) -> None:
        cmd = build_ruff_command("/usr/bin/ruff", ["src", "tests"])
        assert cmd[-2:] == ["src", "tests"]


class TestRunRuffCheckImpl:
    """Tests for run_ruff_check_impl."""

    @patch("os.path.isdir", return_value=True)
    @patch(f"{MODULE_PATH}.execute_command")
    def test_no_violations(self, mock_exec: Any, _mock_isdir: Any) -> None:
        mock_exec.return_value = make_command_result(return_code=0, stdout="[]")

        result = run_ruff_check_impl(
            "/usr/bin/ruff",
            "/project",
            ["src"],
        )

        assert result == "No ruff issues found."

    @patch("os.path.isdir", return_value=True)
    @patch(f"{MODULE_PATH}.execute_command")
    def test_with_violations(self, mock_exec: Any, _mock_isdir: Any) -> None:
        output = _make_ruff_json(
            [
                {
                    "code": "E501",
                    "message": "Line too long",
                    "filename": "/project/src/a.py",
                },
            ]
        )
        mock_exec.return_value = make_command_result(return_code=1, stdout=output)

        result = run_ruff_check_impl(
            "/usr/bin/ruff",
            "/project",
            ["src"],
        )

        assert "E501" in result
        assert "Line too long" in result

    @patch("os.path.isdir", return_value=True)
    @patch(f"{MODULE_PATH}.execute_command")
    def test_error_exit_code_2(self, mock_exec: Any, _mock_isdir: Any) -> None:
        mock_exec.return_value = make_command_result(
            return_code=2,
            stderr="error: invalid config",
        )

        with pytest.raises(ToolFailure) as exc_info:
            run_ruff_check_impl(
                "/usr/bin/ruff",
                "/project",
                ["src"],
            )

        assert "Ruff error" in str(exc_info.value)
        assert "invalid config" in str(exc_info.value)

    @patch("os.path.isdir", return_value=True)
    @patch(f"{MODULE_PATH}.execute_command")
    def test_execution_error(self, mock_exec: Any, _mock_isdir: Any) -> None:
        mock_exec.return_value = make_command_result(
            execution_error="FileNotFoundError: ruff not found",
        )

        with pytest.raises(ToolFailure) as exc_info:
            run_ruff_check_impl(
                "/usr/bin/ruff",
                "/project",
                ["src"],
            )

        assert "execution error" in str(exc_info.value).lower()

    @patch("os.path.isdir", return_value=True)
    @patch(f"{MODULE_PATH}.execute_command")
    def test_timeout(self, mock_exec: Any, _mock_isdir: Any) -> None:
        mock_exec.return_value = make_command_result(
            timed_out=True,
            execution_error="Command timed out after 30 seconds",
        )

        with pytest.raises(ToolFailure) as exc_info:
            run_ruff_check_impl(
                "/usr/bin/ruff",
                "/project",
                ["src"],
                timeout_seconds=30,
            )

        assert "timed out" in str(exc_info.value).lower()
        assert "30 seconds" in str(exc_info.value)

    @patch("os.path.isdir", return_value=True)
    @patch(f"{MODULE_PATH}.execute_command")
    def test_forwards_timeout(self, mock_exec: Any, _mock_isdir: Any) -> None:
        """timeout_seconds reaches execute_command."""
        mock_exec.return_value = make_command_result(return_code=0, stdout="[]")

        run_ruff_check_impl("/usr/bin/ruff", "/project", ["src"], timeout_seconds=45)

        assert mock_exec.call_args[1]["timeout_seconds"] == 45

    @patch("os.path.isdir", return_value=True)
    @patch(f"{MODULE_PATH}.execute_command")
    def test_default_timeout(self, mock_exec: Any, _mock_isdir: Any) -> None:
        """Omitting timeout_seconds uses the shared default."""
        mock_exec.return_value = make_command_result(return_code=0, stdout="[]")

        run_ruff_check_impl("/usr/bin/ruff", "/project", ["src"])

        assert mock_exec.call_args[1]["timeout_seconds"] == 120

    def test_invalid_project_dir(self) -> None:
        """Raise FileNotFoundError when project_dir does not exist."""
        with pytest.raises(FileNotFoundError, match="not-a-real-dir"):
            run_ruff_check_impl("/usr/bin/ruff", "/not-a-real-dir", ["src"])

    @pytest.mark.parametrize("flag", ["--statistics", "--fix", "--fix-only"])
    @patch("os.path.isdir", return_value=True)
    @patch(f"{MODULE_PATH}.execute_command")
    def test_rejected_flags(self, mock_exec: Any, _mock_isdir: Any, flag: str) -> None:
        """Rejected flags raise without running ruff."""
        with pytest.raises(ToolFailure) as exc_info:
            run_ruff_check_impl(
                "/usr/bin/ruff", "/project", ["src"], extra_args=["--preview", flag]
            )

        result = str(exc_info.value)
        if flag == "--statistics":
            assert result == _STATISTICS_ERROR
        else:
            assert flag in result
            assert "run_ruff_fix" in result
        mock_exec.assert_not_called()

    @pytest.mark.parametrize(
        ("extra_args", "hinted"), [(["--preview"], True), (None, False)]
    )
    @patch("os.path.isdir", return_value=True)
    @patch(f"{MODULE_PATH}.execute_command")
    def test_parse_error_hint(
        self,
        mock_exec: Any,
        _mock_isdir: Any,
        extra_args: list[str] | None,
        hinted: bool,
    ) -> None:
        """The extra_args hint is added to parse errors only when extra_args were passed."""
        output = json.dumps([{"code": "E501", "message": "x", "filename": "a.py"}])
        mock_exec.return_value = make_command_result(return_code=1, stdout=output)

        with pytest.raises(ToolFailure) as exc_info:
            run_ruff_check_impl(
                "/usr/bin/ruff", "/project", ["src"], extra_args=extra_args
            )

        result = str(exc_info.value)
        assert "location" in result
        assert ("extra_args" in result) is hinted


class TestRunRuffFixImpl:
    """Tests for run_ruff_fix_impl."""

    def test_invalid_project_dir(self) -> None:
        """Raise FileNotFoundError when project_dir does not exist."""
        with pytest.raises(FileNotFoundError, match="not-a-real-dir"):
            run_ruff_fix_impl("/usr/bin/ruff", "/not-a-real-dir", ["src"])

    @patch("os.path.isdir", return_value=True)
    @patch(f"{MODULE_PATH}.execute_command")
    def test_statistics_rejected(self, mock_exec: Any, _mock_isdir: Any) -> None:
        """--statistics raises without running ruff."""
        with pytest.raises(ToolFailure) as exc_info:
            run_ruff_fix_impl(
                "/usr/bin/ruff", "/project", ["src"], extra_args=["--statistics"]
            )

        assert str(exc_info.value) == _STATISTICS_ERROR
        mock_exec.assert_not_called()

    @patch("os.path.isdir", return_value=True)
    @patch(f"{MODULE_PATH}.execute_command")
    def test_unsafe_fixes_accepted(self, mock_exec: Any, _mock_isdir: Any) -> None:
        """--unsafe-fixes still runs ruff."""
        mock_exec.return_value = make_command_result(return_code=0, stdout="[]")

        run_ruff_fix_impl(
            "/usr/bin/ruff", "/project", ["src"], extra_args=["--unsafe-fixes"]
        )

        assert "--unsafe-fixes" in mock_exec.call_args[0][0]

    @patch("os.path.isdir", return_value=True)
    @patch(f"{MODULE_PATH}.execute_command")
    def test_applies_fixes(self, mock_exec: Any, _mock_isdir: Any) -> None:
        pre_check_output = _make_ruff_json(
            [
                {
                    "code": "F401",
                    "message": "Unused import",
                    "filename": "/project/src/a.py",
                    "fix": {"applicability": "safe", "edits": []},
                },
                {
                    "code": "F401",
                    "message": "Unused import",
                    "filename": "/project/src/b.py",
                    "fix": {"applicability": "safe", "edits": []},
                },
            ]
        )
        post_fix_output = "[]"  # All fixed

        mock_exec.side_effect = [
            make_command_result(return_code=1, stdout=pre_check_output),
            make_command_result(return_code=0, stdout=post_fix_output),
        ]

        result = run_ruff_fix_impl(
            "/usr/bin/ruff",
            "/project",
            ["src"],
        )

        assert "2 files" in result
        assert mock_exec.call_count == 2
        # Second call should have --fix
        fix_cmd = mock_exec.call_args_list[1][0][0]
        assert "--fix" in fix_cmd

    @patch("os.path.isdir", return_value=True)
    @patch(f"{MODULE_PATH}.execute_command")
    def test_no_fixable_violations(self, mock_exec: Any, _mock_isdir: Any) -> None:
        output = _make_ruff_json(
            [
                {"code": "E501", "message": "Line too long", "fix": None},
            ]
        )
        mock_exec.return_value = make_command_result(return_code=1, stdout=output)

        result = run_ruff_fix_impl(
            "/usr/bin/ruff",
            "/project",
            ["src"],
        )

        assert "no fixable" in result.lower() or "no files modified" in result.lower()
        # Should only call once (pre-check only, no fix needed)
        mock_exec.assert_called_once()

    @patch("os.path.isdir", return_value=True)
    @patch(f"{MODULE_PATH}.execute_command")
    def test_execution_error(self, mock_exec: Any, _mock_isdir: Any) -> None:
        mock_exec.return_value = make_command_result(
            execution_error="FileNotFoundError: ruff not found",
        )

        with pytest.raises(ToolFailure) as exc_info:
            run_ruff_fix_impl("/usr/bin/ruff", "/project", ["src"])

        assert str(exc_info.value) == (
            "Ruff execution error: FileNotFoundError: ruff not found"
        )
        mock_exec.assert_called_once()

    @patch("os.path.isdir", return_value=True)
    @patch(f"{MODULE_PATH}.execute_command")
    def test_timeout(self, mock_exec: Any, _mock_isdir: Any) -> None:
        mock_exec.return_value = make_command_result(
            timed_out=True,
            execution_error="Command timed out after 30 seconds",
        )

        with pytest.raises(ToolFailure) as exc_info:
            run_ruff_fix_impl("/usr/bin/ruff", "/project", ["src"], timeout_seconds=30)

        assert str(exc_info.value) == "Ruff timed out after 30 seconds."
        mock_exec.assert_called_once()

    @patch("os.path.isdir", return_value=True)
    @patch(f"{MODULE_PATH}.execute_command")
    def test_fix_apply_timeout(self, mock_exec: Any, _mock_isdir: Any) -> None:
        """A timeout while applying fixes raises and names the changed files."""
        mock_exec.side_effect = [
            make_command_result(return_code=1, stdout=_FIXABLE_JSON),
            make_command_result(
                timed_out=True,
                execution_error="Command timed out after 30 seconds",
            ),
        ]

        with pytest.raises(ToolFailure) as exc_info:
            run_ruff_fix_impl("/usr/bin/ruff", "/project", ["src"], timeout_seconds=30)

        assert str(exc_info.value) == (
            "Ruff fix timed out after 30 seconds.\n"
            f"Fixes may have been applied to: {_A_PY}"
        )

    @patch("os.path.isdir", return_value=True)
    @patch(f"{MODULE_PATH}.execute_command")
    def test_fix_execution_error(self, mock_exec: Any, _mock_isdir: Any) -> None:
        """An execution error while applying fixes names the changed files."""
        mock_exec.side_effect = [
            make_command_result(return_code=1, stdout=_FIXABLE_JSON),
            make_command_result(execution_error="OSError: boom"),
        ]

        with pytest.raises(ToolFailure) as exc_info:
            run_ruff_fix_impl("/usr/bin/ruff", "/project", ["src"])

        assert str(exc_info.value) == (
            "Ruff fix execution error: OSError: boom\n"
            f"Fixes may have been applied to: {_A_PY}"
        )

    @patch("os.path.isdir", return_value=True)
    @patch(f"{MODULE_PATH}.execute_command")
    def test_forwards_timeout_to_both_calls(
        self, mock_exec: Any, _mock_isdir: Any
    ) -> None:
        """Both the pre-check and the apply call receive timeout_seconds."""
        mock_exec.side_effect = [
            make_command_result(return_code=1, stdout=_FIXABLE_JSON),
            make_command_result(return_code=0, stdout="[]"),
        ]

        run_ruff_fix_impl("/usr/bin/ruff", "/project", ["src"], timeout_seconds=45)

        assert mock_exec.call_count == 2
        for call in mock_exec.call_args_list:
            assert call[1]["timeout_seconds"] == 45

    @patch("os.path.isdir", return_value=True)
    @patch(f"{MODULE_PATH}.execute_command")
    def test_default_timeout(self, mock_exec: Any, _mock_isdir: Any) -> None:
        """Omitting timeout_seconds uses the shared default."""
        mock_exec.return_value = make_command_result(return_code=0, stdout="[]")

        run_ruff_fix_impl("/usr/bin/ruff", "/project", ["src"])

        assert mock_exec.call_args[1]["timeout_seconds"] == 120

    @patch("os.path.isdir", return_value=True)
    @patch(f"{MODULE_PATH}.execute_command")
    def test_pre_check_exit_code_2(self, mock_exec: Any, _mock_isdir: Any) -> None:
        """Raise when pre-check exits with code 2."""
        mock_exec.return_value = make_command_result(
            return_code=2, stderr="error: invalid config"
        )

        with pytest.raises(ToolFailure) as exc_info:
            run_ruff_fix_impl("/usr/bin/ruff", "/project", ["src"])

        assert str(exc_info.value) == "Ruff error: error: invalid config"
        mock_exec.assert_called_once()

    @patch("os.path.isdir", return_value=True)
    @patch(f"{MODULE_PATH}.execute_command")
    def test_pre_check_parse_error(self, mock_exec: Any, _mock_isdir: Any) -> None:
        """Raise the parse error of the pre-check output."""
        mock_exec.return_value = make_command_result(
            return_code=1, stdout="not valid json"
        )

        with pytest.raises(ToolFailure) as exc_info:
            run_ruff_fix_impl("/usr/bin/ruff", "/project", ["src"])

        assert "Failed to parse ruff JSON output" in str(exc_info.value)
        assert "Fixes may have been applied" not in str(exc_info.value)
        mock_exec.assert_called_once()

    @patch("os.path.isdir", return_value=True)
    @patch(f"{MODULE_PATH}.execute_command")
    def test_fix_exit_code_2(self, mock_exec: Any, _mock_isdir: Any) -> None:
        """Return error when fix step exits with code 2."""
        pre_check_output = _make_ruff_json(
            [
                {
                    "code": "F401",
                    "message": "Unused import",
                    "filename": "/project/src/a.py",
                    "fix": {"applicability": "safe", "edits": []},
                },
            ]
        )
        mock_exec.side_effect = [
            make_command_result(return_code=1, stdout=pre_check_output),
            make_command_result(return_code=2, stderr="error: fix failed"),
        ]

        with pytest.raises(ToolFailure) as exc_info:
            run_ruff_fix_impl("/usr/bin/ruff", "/project", ["src"])

        assert str(exc_info.value) == (
            "Ruff fix error: error: fix failed\n"
            f"Fixes may have been applied to: {_A_PY}"
        )
        assert mock_exec.call_count == 2

    @patch("os.path.isdir", return_value=True)
    @patch(f"{MODULE_PATH}.execute_command")
    def test_post_fix_parse_error(self, mock_exec: Any, _mock_isdir: Any) -> None:
        """Return error when post-fix output cannot be parsed."""
        pre_check_output = _make_ruff_json(
            [
                {
                    "code": "F401",
                    "message": "Unused import",
                    "filename": "/project/src/a.py",
                    "fix": {"applicability": "safe", "edits": []},
                },
            ]
        )
        mock_exec.side_effect = [
            make_command_result(return_code=1, stdout=pre_check_output),
            make_command_result(return_code=1, stdout="not valid json"),
        ]

        with pytest.raises(ToolFailure) as exc_info:
            run_ruff_fix_impl("/usr/bin/ruff", "/project", ["src"])

        message = str(exc_info.value)
        assert message.startswith(
            "Ruff applied fixes but could not parse remaining issues: "
        )
        assert message.endswith(f"\nFixes may have been applied to: {_A_PY}")
        assert mock_exec.call_count == 2
