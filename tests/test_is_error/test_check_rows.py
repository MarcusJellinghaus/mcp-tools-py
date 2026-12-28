"""isError rows of the check tools, through a real client session."""

from pathlib import Path
from unittest.mock import patch

import pytest

from mcp_tools_py.code_checker_bandit.models import BanditResult
from mcp_tools_py.code_checker_deptry.runners import DeptryResult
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


def _write(project: Path, name: str, text: str) -> None:
    (project / "src" / "pkg" / name).write_text(text, encoding="utf-8")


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


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "targets", "message"),
    [
        pytest.param(
            "run_bandit_check",
            ["missing"],
            "target_directories not found: missing",
            id="bandit-missing",
        ),
        pytest.param(
            "run_bandit_check",
            [],
            "target_directories must not be empty",
            id="bandit-empty-list",
        ),
        pytest.param(
            "run_deptry_check",
            ["src/pkg/__init__.py"],
            "not found or not a folder: src/pkg/__init__.py",
            id="deptry-file",
        ),
        pytest.param(
            "run_ruff_check",
            ["missing"],
            "target_directories not found: missing",
            id="ruff-missing",
        ),
    ],
)
async def test_unusable_targets_of_other_checks_are_errors(
    project: Path, tool: str, targets: list[str], message: str
) -> None:
    """bandit, deptry and ruff refuse a named target that cannot be used."""
    is_error, text = await call_tool(project, tool, {"target_directories": targets})
    assert is_error
    assert message in text


@pytest.mark.asyncio
async def test_bandit_finding_is_not_an_error(project: Path) -> None:
    """A bandit finding means the check ran."""
    _write(project, "checks.py", "def check(x: int) -> None:\n    assert x\n")
    is_error, text = await call_tool(
        project, "run_bandit_check", {"target_directories": ["src"]}
    )
    assert not is_error
    assert "B101" in text


@pytest.mark.asyncio
async def test_bandit_files_not_scanned_is_not_an_error(project: Path) -> None:
    """A file bandit cannot parse is reported, not a failed run."""
    _write(project, "broken.py", "def broken(:\n    pass\n")
    is_error, _ = await call_tool(
        project, "run_bandit_check", {"target_directories": ["src"]}
    )
    assert not is_error


@pytest.mark.asyncio
async def test_bandit_empty_error_text_is_an_error(project: Path) -> None:
    """An error with empty text is still an error, not "no issues"."""
    failed = BanditResult(return_code=2, messages=[], errors=[], error="")
    with patch(
        "mcp_tools_py.checker_tools.bandit_tool.run_bandit_check_impl",
        return_value=failed,
    ):
        is_error, text = await call_tool(
            project, "run_bandit_check", {"target_directories": ["src"]}
        )
    assert is_error
    assert "bandit error:" in text


@pytest.mark.asyncio
async def test_deptry_timeout_is_an_error(project: Path) -> None:
    """A deptry run that timed out did not check anything."""
    timed_out = DeptryResult(
        return_code=-1,
        messages=[],
        error="timed out after 5 seconds",
        timed_out=True,
    )
    with patch(
        "mcp_tools_py.checker_tools.deptry_tool.run_deptry_check_impl",
        return_value=timed_out,
    ):
        is_error, text = await call_tool(
            project, "run_deptry_check", {"target_directories": ["src"]}
        )
    assert is_error
    assert "deptry error: timed out after 5 seconds" in text


@pytest.mark.asyncio
async def test_vulture_dead_code_is_not_an_error(project: Path) -> None:
    """Dead code (vulture exit 3) is a finding."""
    _write(
        project, "dead.py", "import os\n\n\ndef unused_function() -> None:\n    pass\n"
    )
    is_error, text = await call_tool(
        project, "run_vulture_check", {"target_directories": ["src"]}
    )
    assert not is_error
    assert "unused" in text


@pytest.mark.asyncio
async def test_vulture_syntax_error_is_not_an_error(project: Path) -> None:
    """A file vulture cannot parse (exit 1) is reported, not a failed run."""
    _write(project, "broken.py", "def broken(:\n    pass\n")
    is_error, _ = await call_tool(
        project, "run_vulture_check", {"target_directories": ["src"]}
    )
    assert not is_error


@pytest.mark.asyncio
async def test_vulture_unknown_option_is_an_error(project: Path) -> None:
    """vulture refusing its arguments (exit 2) means the check did not run."""
    is_error, text = await call_tool(
        project,
        "run_vulture_check",
        {"target_directories": ["src"], "extra_args": ["--no-such-option"]},
    )
    assert is_error
    assert "--no-such-option" in text


@pytest.mark.asyncio
async def test_ruff_finding_is_not_an_error(project: Path) -> None:
    """A ruff finding means the check ran."""
    _write(project, "unused.py", "import os\n")
    is_error, text = await call_tool(
        project, "run_ruff_check", {"target_directories": ["src"]}
    )
    assert not is_error
    assert "F401" in text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("extra_args", "message"),
    [
        pytest.param(["--statistics"], "--statistics", id="statistics"),
        pytest.param(["--no-such-option"], "Ruff error:", id="unknown-option"),
    ],
)
async def test_ruff_refused_arguments_are_errors(
    project: Path, extra_args: list[str], message: str
) -> None:
    """A rejected flag or ruff refusing its arguments means no check ran."""
    is_error, text = await call_tool(
        project,
        "run_ruff_check",
        {"target_directories": ["src"], "extra_args": extra_args},
    )
    assert is_error
    assert message in text
