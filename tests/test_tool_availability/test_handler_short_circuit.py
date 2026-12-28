"""Tests that tool handlers short-circuit when their tool is unavailable."""

from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from mcp.server.fastmcp.exceptions import ToolError

from mcp_tools_py.code_checker_tach.runners import TachResult
from tests._pytest_results import make_pytest_results
from tests._tool_capture import capture_tools
from tests.conftest import make_environment_info
from tests.test_tool_availability._helpers import (
    _create_server,
    _dummy_python,
    _patched_tool_env,
)

_GET_ENVIRONMENT_INFO = "mcp_tools_py.utils.tool_context.get_environment_info"
_PYTEST_RUNNER = "mcp_tools_py.checker_tools.pytest_tool.check_code_with_pytest"


class TestToolHandlerShortCircuit:
    """Test that tool handlers return immediate error when tool unavailable."""

    def _server_with(self, tmp_path: Path) -> tuple[Any, Any]:
        """Build a server over a dummy interpreter under `tmp_path`.

        The environment it reports is not pinned here — a caller that cares
        patches `get_environment_info` around the tool call itself.

        Returns:
            The server and the dict of tools it registered.
        """
        with patch("mcp.server.fastmcp.FastMCP") as mock_fastmcp:
            registered_tools = capture_tools(mock_fastmcp.return_value)
            server = _create_server(
                project_dir=Path("/project"),
                python_executable=_dummy_python(tmp_path),
            )
        return server, registered_tools

    def test_pytest_unavailable_raises(self, tmp_path: Path) -> None:
        """When pytest is unavailable, the tool raises ToolError."""
        _, tools = self._server_with(tmp_path)

        with (
            patch(
                _GET_ENVIRONMENT_INFO, return_value=make_environment_info(pytest=False)
            ),
            pytest.raises(ToolError) as exc_info,
        ):
            tools["run_pytest_check"]()

        result = str(exc_info.value)
        assert "pytest is not available" in result
        assert "Restart the server" in result

    def test_pytest_json_report_missing_raises(self, tmp_path: Path) -> None:
        """Without pytest-json-report in the project env, pytest is never run."""
        _, tools = self._server_with(tmp_path)

        with (
            patch(
                _GET_ENVIRONMENT_INFO,
                return_value=make_environment_info(distributions={}),
            ),
            patch(_PYTEST_RUNNER) as mock_check,
            pytest.raises(ToolError) as exc_info,
        ):
            tools["run_pytest_check"]()

        result = str(exc_info.value)
        assert "pytest-json-report is not available" in result
        assert "Restart the server" in result
        mock_check.assert_not_called()

    def test_pylint_unavailable_raises(self, tmp_path: Path) -> None:
        """When pylint is unavailable, the tool raises ToolError."""
        _, tools = self._server_with(tmp_path)

        with (
            patch(
                _GET_ENVIRONMENT_INFO, return_value=make_environment_info(pylint=False)
            ),
            pytest.raises(ToolError) as exc_info,
        ):
            tools["run_pylint_check"]()

        assert "pylint is not available" in str(exc_info.value)
        assert "Restart the server" in str(exc_info.value)

    def test_mypy_unavailable_raises(self, tmp_path: Path) -> None:
        """When mypy is unavailable, the tool raises ToolError."""
        _, tools = self._server_with(tmp_path)

        with (
            patch(
                _GET_ENVIRONMENT_INFO, return_value=make_environment_info(mypy=False)
            ),
            pytest.raises(ToolError) as exc_info,
        ):
            tools["run_mypy_check"]()

        assert "mypy is not available" in str(exc_info.value)
        assert "Restart the server" in str(exc_info.value)

    def test_available_tool_runs_normally(
        self, tmp_path: Path, all_modules_importable: Any
    ) -> None:
        """When tool is available, normal execution proceeds."""
        _, tools = self._server_with(tmp_path)

        with patch(_PYTEST_RUNNER) as mock_check:
            mock_check.return_value = make_pytest_results(
                summary={"passed": 5, "failed": 0, "error": 0, "collected": 5},
            )
            result = tools["run_pytest_check"]()

        assert "not available" not in result
        assert "Pytest check completed" in result
        assert "Passed: 5" in result

    def test_resolved_interpreter_passed_to_pytest_runner(
        self, all_modules_importable: Any
    ) -> None:
        """The interpreter the context resolved is passed to the runner."""
        with (
            patch("mcp.server.fastmcp.FastMCP") as mock_fastmcp,
            patch(_PYTEST_RUNNER) as mock_check,
            patch(
                "mcp_tools_py.utils.python_environment.os.path.exists",
                return_value=True,
            ),
        ):
            registered_tools = capture_tools(mock_fastmcp.return_value)
            mock_check.return_value = make_pytest_results(
                summary={"passed": 1, "failed": 0, "error": 0, "collected": 1},
            )

            server = _create_server(
                project_dir=Path("/project"),
                python_executable="/custom/python",
            )

            registered_tools["run_pytest_check"]()

            mock_check.assert_called_once()
            call_kwargs = mock_check.call_args
            assert call_kwargs.kwargs["python_executable"] == str(
                server.context.environment.interpreter
            )
            assert call_kwargs.kwargs["python_executable"] == str(
                Path("/custom/python")
            )

    def test_venv_bin_derived_from_resolved_python(
        self, all_modules_importable: Any
    ) -> None:
        """The PATH prepend follows the interpreter, not `--venv-path`."""
        with (
            patch("mcp.server.fastmcp.FastMCP") as mock_fastmcp,
            patch(_PYTEST_RUNNER) as mock_check,
            patch(
                "mcp_tools_py.utils.python_environment.os.path.exists",
                return_value=True,
            ),
        ):
            registered_tools = capture_tools(mock_fastmcp.return_value)
            mock_check.return_value = make_pytest_results(
                summary={"passed": 1, "failed": 0, "error": 0, "collected": 1},
            )

            server = _create_server(
                project_dir=Path("/project"),
                python_executable="/custom/python",
            )

            registered_tools["run_pytest_check"]()

            venv_bin = mock_check.call_args.kwargs["venv_bin"]
            assert venv_bin == str(server.context.environment.bin_dir)
            assert venv_bin == str(Path("/custom"))

    def test_lint_imports_unavailable_raises(self, tmp_path: Path) -> None:
        """A tool env without the script names that directory, like the others."""
        with _patched_tool_env(tmp_path) as tool_bin_dir:
            with patch("mcp.server.fastmcp.FastMCP") as mock_fastmcp:
                tools = capture_tools(mock_fastmcp.return_value)
                _create_server(
                    project_dir=Path("/project"),
                    python_executable=_dummy_python(tmp_path),
                )

            with pytest.raises(ToolError) as exc_info:
                tools["run_lint_imports_check"]()

        result = str(exc_info.value)
        assert "lint-imports is not available" in result
        assert str(tool_bin_dir) in result
        assert "reinstall mcp-tools-py" in result

    def test_lint_imports_runs_from_the_tool_env(self, tmp_path: Path) -> None:
        """lint-imports runs from the tool env even when the project env lacks it."""
        with _patched_tool_env(tmp_path, "lint-imports"):
            with patch("mcp.server.fastmcp.FastMCP") as mock_fastmcp:
                tools = capture_tools(mock_fastmcp.return_value)
                _create_server(
                    project_dir=Path("/project"),
                    python_executable=_dummy_python(tmp_path),
                )

            with patch(
                "mcp_tools_py.checker_tools.lint_imports_tool."
                "run_lint_imports_check_impl",
                return_value="=== PASSED ===",
            ):
                result = tools["run_lint_imports_check"]()

        assert result == "=== PASSED ==="

    def test_console_script_runs_from_tool_env(self, tmp_path: Path) -> None:
        """tach runs from the tool env even when the project env lacks it."""
        with _patched_tool_env(tmp_path, "tach"):
            with patch("mcp.server.fastmcp.FastMCP") as mock_fastmcp:
                tools = capture_tools(mock_fastmcp.return_value)
                _create_server(
                    project_dir=Path("/project"),
                    python_executable=_dummy_python(tmp_path),
                )

            with patch(
                "mcp_tools_py.checker_tools.tach_tool.run_tach",
                return_value=TachResult(None, 0, [], None),
            ):
                result = tools["run_tach_check"]()

        assert result == "tach check passed (no output)."
