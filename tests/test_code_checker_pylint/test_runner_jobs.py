"""Tests for the --jobs argument and workers_note in get_pylint_results()."""

from collections.abc import Iterator
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_tools_py.code_checker_pylint.runners import get_pylint_results
from tests.conftest import make_command_result

_RUNNERS = "mcp_tools_py.code_checker_pylint.runners"


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A project directory with a ``src/`` target."""
    (tmp_path / "src").mkdir()
    return tmp_path


@pytest.fixture
def execute() -> Iterator[MagicMock]:
    """The patched subprocess call, returning an empty pylint report."""
    with patch(
        f"{_RUNNERS}.execute_command", return_value=make_command_result(stdout="[]")
    ) as mocked:
        yield mocked


class TestCommand:
    """The resolved --jobs goes before extra_args."""

    def test_jobs_before_extra_args(self, project: Path, execute: MagicMock) -> None:
        with patch(
            f"{_RUNNERS}.resolve_pylint_jobs", return_value=("--jobs=3", "NOTE")
        ) as resolver:
            result = get_pylint_results(
                str(project),
                "python",
                extra_args=["--disable=C"],
                target_directories=["src"],
            )
        resolver.assert_called_once_with(str(project), ["--disable=C"])
        command = execute.call_args.kwargs["command"]
        assert command == [
            "python",
            "-m",
            "pylint",
            "--output-format=json",
            "--jobs=3",
            "--disable=C",
            "src",
        ]
        assert result.error is None
        assert result.workers_note == "NOTE"

    def test_no_jobs_arg(self, project: Path, execute: MagicMock) -> None:
        with patch(f"{_RUNNERS}.resolve_pylint_jobs", return_value=(None, "NOTE")):
            result = get_pylint_results(
                str(project), "python", target_directories=["src"]
            )
        command = execute.call_args.kwargs["command"]
        assert not any(arg.startswith("--jobs") for arg in command)
        assert result.workers_note == "NOTE"


class TestNoteOnErrors:
    """Every result after target validation carries the note."""

    @pytest.mark.parametrize(
        "command_result",
        [
            make_command_result(
                return_code=1, timed_out=True, execution_error="timed out"
            ),
            make_command_result(return_code=1, execution_error="boom"),
            make_command_result(stdout="not json"),
        ],
        ids=["timeout", "execution-error", "parse-error"],
    )
    def test_note_present(self, project: Path, command_result: object) -> None:
        with (
            patch(f"{_RUNNERS}.resolve_pylint_jobs", return_value=(None, "NOTE")),
            patch(f"{_RUNNERS}.execute_command", return_value=command_result),
        ):
            result = get_pylint_results(
                str(project), "python", target_directories=["src"]
            )
        assert result.error is not None
        assert result.workers_note == "NOTE"

    def test_no_valid_directories_no_note(self, tmp_path: Path) -> None:
        with patch(f"{_RUNNERS}.resolve_pylint_jobs") as resolver:
            result = get_pylint_results(
                str(tmp_path), "python", target_directories=["missing"]
            )
        resolver.assert_not_called()
        assert result.error is not None
        assert result.workers_note is None
