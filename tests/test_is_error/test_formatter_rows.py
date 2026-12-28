"""isError rows of run_format_code, through a real client session."""

from pathlib import Path
from unittest.mock import patch

import pytest

from mcp_tools_py.formatter.models import FormatterResult
from tests.test_is_error._session import call_tool

_RUFF_PYPROJECT = '[tool.ruff.format]\nquote-style = "double"\n'
_FORMATTED = "import os\nimport sys\n\nprint(os.sep, sys.argv)\n"
_UNFORMATTED = "x=[1,2]\n"


def _project(tmp_path: Path, files: dict[str, str]) -> Path:
    """A ruff-formatted project with `files` under it."""
    (tmp_path / "pyproject.toml").write_text(_RUFF_PYPROJECT, encoding="utf-8")
    for name, text in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return tmp_path


@pytest.mark.asyncio
async def test_formatted_project_is_not_an_error(tmp_path: Path) -> None:
    """Every step ran on a clean project."""
    project = _project(tmp_path, {"src/mod.py": _FORMATTED})
    is_error, text = await call_tool(
        project, "run_format_code", {"target_directories": ["src"]}
    )
    assert not is_error
    assert "## ruff_format" in text


@pytest.mark.asyncio
async def test_would_reformat_is_not_an_error(tmp_path: Path) -> None:
    """A file that needs formatting is a finding in check mode."""
    project = _project(tmp_path, {"src/mod.py": _UNFORMATTED})
    is_error, text = await call_tool(
        project,
        "run_format_code",
        {"target_directories": ["src"], "check_only": True},
    )
    assert not is_error
    assert "src/mod.py" in text


@pytest.mark.asyncio
async def test_unparsable_file_is_not_an_error(tmp_path: Path) -> None:
    """ruff skips a file it cannot parse and formats the others."""
    project = _project(
        tmp_path, {"src/good.py": _UNFORMATTED, "src/bad.py": "def f(:\n"}
    )
    is_error, text = await call_tool(
        project,
        "run_format_code",
        {"steps": ["ruff_format"], "target_directories": ["src"]},
    )
    assert not is_error
    assert "src/bad.py" in text
    assert (project / "src" / "good.py").read_text(encoding="utf-8") == "x = [1, 2]\n"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("steps", "expected"),
    [([], "must not be empty"), (["nope"], "Invalid formatter steps: ['nope']")],
    ids=["empty", "unknown"],
)
async def test_bad_steps_are_an_error(
    tmp_path: Path, steps: list[str], expected: str
) -> None:
    """Steps the tool cannot run are refused."""
    project = _project(tmp_path, {"src/mod.py": _FORMATTED})
    is_error, text = await call_tool(
        project, "run_format_code", {"steps": steps, "target_directories": ["src"]}
    )
    assert is_error
    assert expected in text


@pytest.mark.asyncio
async def test_missing_target_directory_is_an_error(tmp_path: Path) -> None:
    """A named folder that does not exist is refused."""
    project = _project(tmp_path, {"src/mod.py": _FORMATTED})
    is_error, text = await call_tool(
        project, "run_format_code", {"target_directories": ["missing"]}
    )
    assert is_error
    assert "target_directories not found: missing" in text


@pytest.mark.asyncio
async def test_failed_step_and_skipped_step_are_an_error(tmp_path: Path) -> None:
    """black failing in write mode stops the run; the skipped isort is named."""
    project = _project(tmp_path, {"src/mod.py": _FORMATTED})
    crashed = FormatterResult(
        output="black failed to run: boom",
        success=False,
        files_changed=[],
        failure="failed to run: boom",
    )
    with patch.dict(
        "mcp_tools_py.formatter.runner._STEP_RUNNERS",
        {"black": lambda *args, **kwargs: crashed},
    ):
        is_error, text = await call_tool(
            project,
            "run_format_code",
            {"steps": ["black", "isort"], "target_directories": ["src"]},
        )
    assert is_error
    assert "black failed to run: boom" in text
    assert "Completed steps: (none). Failed: black. Not run: isort." in text
