"""Tests for command line argument handling in main.py."""

import logging
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_tools_py.main import _build_parser, main, parse_args


def test_cli_parse_args_default_timeout() -> None:
    """parse_args returns refactoring_timeout=120 by default."""
    import sys
    from unittest.mock import patch

    from mcp_tools_py.main import parse_args

    with patch.object(sys, "argv", ["prog", "--project-dir", "/tmp/proj"]):
        args = parse_args()
    assert args.refactoring_timeout == 120


def test_cli_parse_args_custom_timeout() -> None:
    """parse_args accepts --refactoring-timeout 60."""
    import sys
    from unittest.mock import patch

    from mcp_tools_py.main import parse_args

    with patch.object(
        sys,
        "argv",
        ["prog", "--project-dir", "/tmp/proj", "--refactoring-timeout", "60"],
    ):
        args = parse_args()
    assert args.refactoring_timeout == 60


def _run_main(project_dir: Path, *extra_args: str) -> None:
    """Run main() with mocked logging setup and server creation."""
    argv = ["mcp-tools-py", "--project-dir", str(project_dir), "--console-only"]
    argv.extend(extra_args)
    with (
        patch("sys.argv", argv),
        patch("mcp_tools_py.main.setup_logging"),
        patch("mcp_tools_py.main.create_server"),
        patch("mcp_tools_py.main.log_environment"),
    ):
        main()


class TestVenvPathDeprecation:
    """Test the soft deprecation of --venv-path."""

    def test_venv_path_hidden_from_help(self) -> None:
        assert "--venv-path" not in _build_parser().format_help()

    def test_venv_path_still_accepted(self) -> None:
        with patch(
            "sys.argv",
            ["mcp-tools-py", "--project-dir", "X", "--venv-path", "Y"],
        ):
            args = parse_args()
        assert args.venv_path == "Y"

    def test_venv_path_logs_deprecation_warning(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        with caplog.at_level(logging.WARNING, logger="mcp_tools_py.main"):
            _run_main(tmp_path, "--venv-path", str(tmp_path))

        warnings = [
            record.getMessage()
            for record in caplog.records
            if record.levelno == logging.WARNING
        ]
        assert any("deprecated" in message for message in warnings)

    def test_no_warning_without_venv_path(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        with caplog.at_level(logging.WARNING, logger="mcp_tools_py.main"):
            _run_main(tmp_path)

        assert not [
            record
            for record in caplog.records
            if "deprecated" in record.getMessage().lower()
        ]

    def test_epilog_does_not_advertise_venv_path(self) -> None:
        epilog = _build_parser().epilog
        assert epilog is not None
        assert "--python-executable" in epilog
        assert "--venv-path" not in epilog


class TestTestFolder:
    """Test the --test-folder default."""

    def test_defaults_to_none(self) -> None:
        with patch("sys.argv", ["mcp-tools-py", "--project-dir", "X"]):
            args = parse_args()
        assert args.test_folder is None

    def test_given_value_is_kept(self) -> None:
        with patch(
            "sys.argv",
            ["mcp-tools-py", "--project-dir", "X", "--test-folder", "checks"],
        ):
            args = parse_args()
        assert args.test_folder == "checks"


def _startup_record(caplog: pytest.LogCaptureFixture) -> logging.LogRecord:
    """Return the single "Starting MCP Tools Py server" record."""
    records = [
        record
        for record in caplog.records
        if record.getMessage() == "Starting MCP Tools Py server"
    ]
    assert len(records) == 1
    return records[0]


class TestStartupLine:
    """Test that the startup line carries every CLI parameter."""

    def test_all_parameters_logged(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        argv = [
            "mcp-tools-py",
            "--project-dir",
            str(tmp_path),
            "--console-only",
            "--test-folder",
            "checks",
        ]
        expected = vars(_build_parser().parse_args(argv[1:]))

        with caplog.at_level(logging.INFO, logger="mcp_tools_py.main"):
            _run_main(tmp_path, "--test-folder", "checks")

        record = _startup_record(caplog)
        for key, value in expected.items():
            assert getattr(record, key) == value, key
        assert record.__dict__["effective_project_dir"] == str(tmp_path.absolute())
        assert record.__dict__["effective_log_file"] is None

    def test_default_log_file(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        argv = ["mcp-tools-py", "--project-dir", str(tmp_path)]
        with (
            caplog.at_level(logging.INFO, logger="mcp_tools_py.main"),
            patch("sys.argv", argv),
            patch("mcp_tools_py.main.setup_logging"),
            patch("mcp_tools_py.main.create_server"),
            patch("mcp_tools_py.main.log_environment"),
        ):
            main()

        record = _startup_record(caplog)
        assert record.__dict__["log_file"] is None
        effective = Path(record.__dict__["effective_log_file"])
        assert effective.parent == tmp_path.absolute() / "logs"
        assert effective.match("mcp_tools_py_*.log")

    def test_explicit_log_file(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        log_path = str(tmp_path / "custom.log")
        argv = [
            "mcp-tools-py",
            "--project-dir",
            str(tmp_path),
            "--log-file",
            log_path,
        ]
        with (
            caplog.at_level(logging.INFO, logger="mcp_tools_py.main"),
            patch("sys.argv", argv),
            patch("mcp_tools_py.main.setup_logging"),
            patch("mcp_tools_py.main.create_server"),
            patch("mcp_tools_py.main.log_environment"),
        ):
            main()

        record = _startup_record(caplog)
        assert record.__dict__["log_file"] == log_path
        assert record.__dict__["effective_log_file"] == log_path


class TestEnvironmentLine:
    """Test that the environment line is logged before the server runs."""

    def test_log_environment_called_before_run(self, tmp_path: Path) -> None:
        server = MagicMock()

        def check_not_running(_context: object) -> None:
            server.run.assert_not_called()

        argv = ["mcp-tools-py", "--project-dir", str(tmp_path), "--console-only"]
        with (
            patch("sys.argv", argv),
            patch("mcp_tools_py.main.setup_logging"),
            patch("mcp_tools_py.main.create_server", return_value=server),
            patch(
                "mcp_tools_py.main.log_environment", side_effect=check_not_running
            ) as mock_log_environment,
        ):
            main()

        mock_log_environment.assert_called_once_with(server.context)
        server.run.assert_called_once()


class TestMissingInterpreter:
    """Test the startup failure for an unresolvable --python-executable."""

    def test_missing_interpreter_exits_with_message(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        argv = [
            "mcp-tools-py",
            "--project-dir",
            str(tmp_path),
            "--console-only",
            "--python-executable",
            str(tmp_path / "missing" / "python"),
        ]
        with (
            patch("sys.argv", argv),
            patch("mcp_tools_py.main.setup_logging"),
            pytest.raises(SystemExit) as exc_info,
        ):
            main()

        assert exc_info.value.code == 1
        captured = capsys.readouterr()
        # stdout is the stdio protocol channel, so the message goes to stderr.
        assert "Error: Python interpreter not found" in captured.err
