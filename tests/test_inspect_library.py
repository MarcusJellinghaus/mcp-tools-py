"""Unit tests for inspect_library: the parent side, and real resolution."""

import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from mcp_tools_py.inspect_library import SOURCE_TIMEOUT_SECONDS, _get_library_source
from mcp_tools_py.utils.environment_info import probe_script_path
from mcp_tools_py.utils.tool_wrapper import ToolFailure
from tests.conftest import make_command_result


def _src(import_path: str, max_lines: int = 200) -> str:
    """Resolve `import_path` in the interpreter running the tests.

    Args:
        import_path: Dotted import path to resolve.
        max_lines: Maximum source lines to return.

    Returns:
        The tool's answer for that path.
    """
    return _get_library_source(import_path, max_lines, sys.executable)


class TestArgumentHandling:
    """Tests for arguments the parent answers without a child process."""

    @pytest.mark.parametrize("bad_value", [0, -5, -1])
    def test_max_lines_invalid_raises(self, bad_value: int) -> None:
        """max_lines in [0, -5, -1] → validation error."""
        with pytest.raises(ToolFailure) as exc_info:
            _src("anything", max_lines=bad_value)

        assert (
            str(exc_info.value)
            == f"max_lines must be a positive integer (>= 1), got: {bad_value}"
        )

    @pytest.mark.parametrize("bad_path", ["", ".", ".."])
    def test_empty_or_malformed_import_path(self, bad_path: str) -> None:
        """Empty or malformed import paths raise a 'not found' failure."""
        with pytest.raises(ToolFailure) as exc_info:
            _src(bad_path)

        assert "not found" in str(exc_info.value).lower()


class TestChildProcess:
    """Tests for how the parent treats the child process it runs."""

    def test_timeout_names_the_import_path(self) -> None:
        """A child that times out raises a failure naming the path."""
        with patch("mcp_tools_py.utils.environment_info.execute_command") as mock_exec:
            mock_exec.return_value = make_command_result(
                return_code=-1,
                timed_out=True,
                execution_error="Process timed out",
            )

            with pytest.raises(ToolFailure) as exc_info:
                _get_library_source("json.encoder", 200, "/some/python")

            message = str(exc_info.value)
            assert "json.encoder" in message
            assert "timed out" in message
            assert str(SOURCE_TIMEOUT_SECONDS) in message

    def test_non_zero_exit_reports_code_and_stderr(self) -> None:
        """A child that crashes raises with its exit code and a stderr snippet."""
        with patch("mcp_tools_py.utils.environment_info.execute_command") as mock_exec:
            mock_exec.return_value = make_command_result(
                return_code=1, stderr="Traceback: boom"
            )

            with pytest.raises(ToolFailure) as exc_info:
                _get_library_source("json.encoder", 200, "/some/python")

            assert str(exc_info.value) == (
                "Error resolving 'json.encoder' (exit 1): Traceback: boom"
            )

    def test_source_not_found_exit_raises_child_stdout(self) -> None:
        """Exit 3 means no source can be delivered; the child's text is the message."""
        with patch("mcp_tools_py.utils.environment_info.execute_command") as mock_exec:
            mock_exec.return_value = make_command_result(
                return_code=3, stdout="Module 'nope' not found"
            )

            with pytest.raises(ToolFailure) as exc_info:
                _get_library_source("nope", 200, "/some/python")

            assert str(exc_info.value) == "Module 'nope' not found"

    def test_missing_interpreter_names_the_interpreter(self) -> None:
        """An interpreter that cannot be run is named in the failure."""
        with patch("mcp_tools_py.utils.environment_info.execute_command") as mock_exec:
            mock_exec.return_value = make_command_result(
                return_code=-1, execution_error="No such file or directory"
            )

            with pytest.raises(ToolFailure) as exc_info:
                _get_library_source("json.encoder", 200, "/no/such/python")

            message = str(exc_info.value)
            assert "/no/such/python" in message
            assert "No such file or directory" in message

    def test_stdout_returned_verbatim(self) -> None:
        """The child's output is the tool's output, unchanged."""
        with patch("mcp_tools_py.utils.environment_info.execute_command") as mock_exec:
            mock_exec.return_value = make_command_result(
                stdout="def foo():\n    return 42\n"
            )

            result = _get_library_source("mod.foo", 200, "/some/python")

            assert result == "def foo():\n    return 42\n"

    def test_invalid_max_lines_runs_no_child(self) -> None:
        """Argument validation needs no environment, so it costs no subprocess."""
        with patch("mcp_tools_py.utils.environment_info.execute_command") as mock_exec:
            with pytest.raises(ToolFailure):
                _get_library_source("json.encoder", 0, "/some/python")

            mock_exec.assert_not_called()

    def test_import_time_output_is_not_returned_as_source(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A module that prints while importing does not pollute the source."""
        package = tmp_path / "banner_pkg"
        package.mkdir()
        (package / "__init__.py").write_text(
            'print("BANNER: importing banner_pkg")\n', encoding="utf-8"
        )
        (package / "thing.py").write_text(
            "def thing() -> int:\n    return 42\n", encoding="utf-8"
        )
        monkeypatch.setenv("PYTHONPATH", str(tmp_path))

        result = _src("banner_pkg.thing.thing")

        assert "BANNER" not in result
        assert result.startswith("def thing()")

    def test_import_side_effects_stay_out_of_the_working_directory(
        self, side_effect_package: tuple[Path, Path]
    ) -> None:
        """Files a library writes on import land in a throwaway directory."""
        fake_project, cwd_record = side_effect_package

        result = _get_library_source("fake_pkg.thing", 200, sys.executable)

        assert "def thing" in result
        assert cwd_record.is_file()
        assert not (fake_project / "marker.txt").exists()
        assert not Path(cwd_record.read_text(encoding="utf-8")).exists()

    def test_command_uses_the_given_interpreter(self) -> None:
        """The command runs the probe under the interpreter passed in."""
        with patch("mcp_tools_py.utils.environment_info.execute_command") as mock_exec:
            mock_exec.return_value = make_command_result(stdout="source")

            _get_library_source("json.encoder", 50, "/some/python")

            command = mock_exec.call_args.args[0]
            assert command == [
                "/some/python",
                str(probe_script_path()),
                "source",
                "json.encoder",
                "50",
            ]


class TestRealImports:
    """Real-import tests against actual installed packages (no mocking)."""

    def test_stdlib_class(self) -> None:
        """json.encoder.JSONEncoder resolves to the real class source."""
        result = _src("json.encoder.JSONEncoder")

        assert "def encode" in result

    def test_module_level(self) -> None:
        """json.encoder resolves to the full module source."""
        result = _src("json.encoder")

        assert "class JSONEncoder" in result

    def test_nested_attribute(self) -> None:
        """json.encoder.JSONEncoder.encode resolves to just the method."""
        method_source = _src("json.encoder.JSONEncoder.encode")
        class_source = _src("json.encoder.JSONEncoder")

        assert "def encode" in method_source
        assert len(method_source) < len(class_source)

    def test_custom_max_lines_truncation(self) -> None:
        """Source cut at max_lines is still delivered, with a truncation note."""
        result = _src("json.encoder.JSONEncoder", max_lines=50)

        assert "truncated" in result
        assert "showing 50 of" in result

    def test_bad_module(self) -> None:
        """Completely unknown package raises 'not found'."""
        with pytest.raises(ToolFailure) as exc_info:
            _src("nonexistent_package.Foo")

        assert "not found" in str(exc_info.value)

    def test_bad_symbol_lists_available(self) -> None:
        """Known module + bad symbol raises, listing available symbols with types."""
        with pytest.raises(ToolFailure) as exc_info:
            _src("json.NoSuchThing")

        message = str(exc_info.value)
        assert "not found in module" in message
        assert "Available symbols:" in message

    def test_third_party_dep(self) -> None:
        """structlog.get_logger resolves (installed through mcp-coder-utils)."""
        result = _src("structlog.get_logger")

        assert "def get_logger" in result

    def test_builtin_type(self) -> None:
        """builtins.dict is a C extension — no source available."""
        with pytest.raises(ToolFailure) as exc_info:
            _src("builtins.dict")

        message = str(exc_info.value)
        assert "Source not available" in message
        assert "built-in/C extension" in message
