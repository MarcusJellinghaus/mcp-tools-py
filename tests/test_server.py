"""Tests for the environment line logged by server.log_environment."""

import logging
import platform
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from mcp_tools_py.server import log_environment
from mcp_tools_py.utils.python_environment import PythonEnvironment
from mcp_tools_py.utils.subprocess_runner import CommandResult
from mcp_tools_py.utils.tool_context import ToolContext

_FIELDS = {
    "python_executable",
    "python_source",
    "python_via_path",
    "python_version",
    "python_version_source",
    "tool_env",
    "tool_python_version",
    "test_folders",
    "test_folders_note",
}


def _own_env() -> PythonEnvironment:
    return PythonEnvironment(Path(sys.executable))


def _context(
    tmp_path: Path,
    environment: PythonEnvironment,
    test_folder: str | None = None,
) -> ToolContext:
    return ToolContext(
        project_dir=tmp_path,
        environment=environment,
        test_folder=test_folder,
        tool_environment=_own_env(),
    )


def _venv_interpreter(tmp_path: Path, cfg: str | None) -> Path:
    """Return a venv interpreter path, writing `pyvenv.cfg` when given."""
    venv = tmp_path / "venv"
    venv.mkdir(exist_ok=True)
    if cfg is not None:
        (venv / "pyvenv.cfg").write_text(cfg, encoding="utf-8")
    return venv / "Scripts" / "python.exe"


def _environment_record(caplog: pytest.LogCaptureFixture) -> logging.LogRecord:
    records = [
        record
        for record in caplog.records
        if record.getMessage() == "Python environment"
    ]
    assert len(records) == 1
    return records[0]


def _run(context: ToolContext, caplog: pytest.LogCaptureFixture) -> logging.LogRecord:
    with caplog.at_level(logging.INFO, logger="mcp_tools_py.server"):
        log_environment(context)
    return _environment_record(caplog)


def _warnings(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    return [r for r in caplog.records if r.levelno == logging.WARNING]


class TestVersionLookup:
    """The Python version is found cheapest first."""

    def test_own_interpreter(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        with patch("mcp_tools_py.server.execute_command") as mock_exec:
            record = _run(_context(tmp_path, _own_env()), caplog)

        mock_exec.assert_not_called()
        assert record.__dict__["python_version"] == platform.python_version()
        assert record.__dict__["python_version_source"] == "sys.executable"

    @pytest.mark.parametrize(
        ("cfg", "expected"),
        [
            ("home = /usr\nversion = 3.13.0\n", "3.13.0"),
            ("version_info = 3.11.9.final.0\n", "3.11.9"),
            ("version_info = 3.11.9\n", "3.11.9"),
            ("version = 3.13.0\nversion_info = 3.11.9.final.0\n", "3.11.9"),
        ],
    )
    def test_pyvenv_cfg(
        self,
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
        cfg: str,
        expected: str,
    ) -> None:
        interpreter = _venv_interpreter(tmp_path, cfg)
        with patch("mcp_tools_py.server.execute_command") as mock_exec:
            record = _run(_context(tmp_path, PythonEnvironment(interpreter)), caplog)

        mock_exec.assert_not_called()
        assert record.__dict__["python_version"] == expected
        assert record.__dict__["python_version_source"] == "pyvenv.cfg"

    def test_subprocess(self, tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
        interpreter = _venv_interpreter(tmp_path, None)
        result = CommandResult(
            return_code=0, stdout="3.12.4\n", stderr="", timed_out=False
        )
        with patch(
            "mcp_tools_py.server.execute_command", return_value=result
        ) as mock_exec:
            record = _run(_context(tmp_path, PythonEnvironment(interpreter)), caplog)

        assert record.__dict__["python_version"] == "3.12.4"
        assert record.__dict__["python_version_source"] == "subprocess"
        mock_exec.assert_called_once()
        command = mock_exec.call_args.args[0]
        assert command[:3] == [str(interpreter), "-I", "-c"]
        assert len(command) == 4
        assert mock_exec.call_args.kwargs["timeout_seconds"] == 2

    @pytest.mark.parametrize(
        ("return_code", "stdout"),
        [(1, ""), (0, "garbage")],
        ids=["failed", "unparsable"],
    )
    def test_failure_logs_warning(
        self,
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
        return_code: int,
        stdout: str,
    ) -> None:
        interpreter = _venv_interpreter(tmp_path, None)
        result = CommandResult(
            return_code=return_code, stdout=stdout, stderr="", timed_out=False
        )
        with patch("mcp_tools_py.server.execute_command", return_value=result):
            record = _run(_context(tmp_path, PythonEnvironment(interpreter)), caplog)

        assert record.__dict__["python_version"] is None
        assert record.__dict__["python_version_source"] is None
        assert any(str(interpreter) in r.getMessage() for r in _warnings(caplog))


class TestInterpreterSource:
    """How the interpreter was found is passed through unchanged."""

    @pytest.mark.parametrize(
        ("source", "via_path"),
        [("--python-executable", True), ("--venv-path", False)],
    )
    def test_source_and_via_path(
        self,
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
        source: str,
        via_path: bool,
    ) -> None:
        interpreter = _venv_interpreter(tmp_path, "version = 3.13.0\n")
        environment = PythonEnvironment(interpreter, source=source, via_path=via_path)
        with patch("mcp_tools_py.server.execute_command") as mock_exec:
            record = _run(_context(tmp_path, environment), caplog)

        mock_exec.assert_not_called()
        assert not _warnings(caplog)
        assert record.__dict__["python_executable"] == str(interpreter)
        assert record.__dict__["python_source"] == source
        assert record.__dict__["python_via_path"] is via_path
        assert record.__dict__["tool_env"] == str(Path(sys.executable))
        assert record.__dict__["tool_python_version"] == platform.python_version()


class TestTestFolders:
    """The test folders in effect come from resolve_test_paths."""

    def test_explicit_test_folder(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        record = _run(_context(tmp_path, _own_env(), test_folder="checks"), caplog)

        assert record.__dict__["test_folders"] == ["checks"]
        assert record.__dict__["test_folders_note"] is None

    def test_missing_testpaths_entry(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        (tmp_path / "pyproject.toml").write_text(
            '[tool.pytest.ini_options]\ntestpaths = ["missing"]\n', encoding="utf-8"
        )
        record = _run(_context(tmp_path, _own_env()), caplog)

        assert record.__dict__["test_folders"] == ["tests"]
        assert record.__dict__["test_folders_note"] is not None

    def test_invalid_pyproject(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        (tmp_path / "pyproject.toml").write_text("[tool.pytest\n", encoding="utf-8")
        record = _run(_context(tmp_path, _own_env()), caplog)

        assert record.__dict__["test_folders"] is None
        assert record.__dict__["test_folders_note"] is None
        assert _warnings(caplog)

    def test_os_error(self, tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
        with patch(
            "mcp_tools_py.server.resolve_test_paths",
            side_effect=OSError("denied"),
        ):
            record = _run(_context(tmp_path, _own_env()), caplog)

        assert record.__dict__["test_folders"] is None
        assert record.__dict__["test_folders_note"] is None
        assert any("denied" in r.getMessage() for r in _warnings(caplog))


def test_record_has_every_field(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    record = _run(_context(tmp_path, _own_env()), caplog)

    assert record.levelno == logging.INFO
    assert _FIELDS.issubset(record.__dict__)
