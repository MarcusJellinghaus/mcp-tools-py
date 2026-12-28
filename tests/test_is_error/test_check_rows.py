"""isError rows of the pylint and mypy tools, through a real client session."""

from pathlib import Path

import pytest

from tests.test_is_error._session import call_tool

_BAD_TARGETS = [
    pytest.param(["missing"], "target_directories not found: missing", id="missing"),
    pytest.param([], "target_directories must not be empty", id="empty-list"),
    pytest.param([""], "target_directories contains an empty entry", id="empty-entry"),
]


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A tiny project: `src/pkg/__init__.py` and a `pyproject.toml`."""
    package = tmp_path / "src" / "pkg"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text('"""Package."""\n', encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "pkg"\nversion = "0.1.0"\n', encoding="utf-8"
    )
    return tmp_path


@pytest.mark.asyncio
@pytest.mark.parametrize("tool", ["run_pylint_check", "run_mypy_check"])
@pytest.mark.parametrize(("targets", "message"), _BAD_TARGETS)
async def test_bad_target_directories_are_errors(
    project: Path, tool: str, targets: list[str], message: str
) -> None:
    """A named target that cannot be used is refused before the check runs."""
    is_error, text = await call_tool(project, tool, {"target_directories": targets})
    assert is_error
    assert message in text


@pytest.mark.asyncio
async def test_mypy_type_error_is_not_an_error(project: Path) -> None:
    """Type errors are findings: the check ran."""
    (project / "src" / "pkg" / "bad.py").write_text(
        'x: int = "text"\n', encoding="utf-8"
    )
    is_error, text = await call_tool(
        project, "run_mypy_check", {"target_directories": ["src"]}
    )
    assert not is_error
    assert "assignment" in text


@pytest.mark.asyncio
async def test_mypy_syntax_error_is_not_an_error(project: Path) -> None:
    """A file mypy cannot parse is a finding (exit 2), not a failed run."""
    (project / "src" / "pkg" / "broken.py").write_text(
        "def broken(:\n    pass\n", encoding="utf-8"
    )
    is_error, text = await call_tool(
        project, "run_mypy_check", {"target_directories": ["src"]}
    )
    assert not is_error
    assert "syntax" in text


@pytest.mark.asyncio
async def test_pylint_unknown_option_is_an_error(project: Path) -> None:
    """pylint refusing its command line means the check did not run."""
    is_error, text = await call_tool(
        project,
        "run_pylint_check",
        {"target_directories": ["src"], "extra_args": ["--no-such-option-xyz"]},
    )
    assert is_error
    assert "Pylint analysis failed" in text


@pytest.mark.asyncio
async def test_mypy_zero_timeout_is_an_error(project: Path) -> None:
    """timeout_seconds=0 is an invalid argument."""
    is_error, text = await call_tool(project, "run_mypy_check", {"timeout_seconds": 0})
    assert is_error
    assert "Error:" in text
