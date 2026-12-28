"""isError rows of lint-imports and tach, through a real client session."""

from pathlib import Path
from unittest.mock import patch

import pytest

from mcp_tools_py.code_checker_tach.runners import TachResult
from tests.conftest import make_command_result
from tests.test_is_error._session import call_tool

_PACKAGE = "rowpkg360"

_IMPORTLINTER = f"""\
[importlinter]
root_package = {_PACKAGE}

[importlinter:contract:no-a-to-b]
name = a must not import b
type = forbidden
source_modules =
    {_PACKAGE}.a
forbidden_modules =
    {_PACKAGE}.b
"""

_TACH = f"""\
source_roots = ["."]

[[modules]]
path = "{_PACKAGE}.a"
depends_on = []

[[modules]]
path = "{_PACKAGE}.b"
depends_on = []
"""

_A_IMPORTS_B = f"from {_PACKAGE} import b\n\nvalue = b.value\n"
_SYNTAX_ERROR = f"from {_PACKAGE} import b\n\n\ndef broken(:\n    pass\n"


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A flat-layout project whose package has modules `a` and `b`, no imports."""
    package = tmp_path / _PACKAGE
    package.mkdir()
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "a.py").write_text("value = 1\n", encoding="utf-8")
    (package / "b.py").write_text("value = 2\n", encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text(
        f'[project]\nname = "{_PACKAGE}"\nversion = "0.1.0"\n', encoding="utf-8"
    )
    return tmp_path


def _write_a(project: Path, text: str) -> None:
    (project / _PACKAGE / "a.py").write_text(text, encoding="utf-8")


@pytest.fixture
def lint_project(project: Path) -> Path:
    """The project with an import-linter contract `a` must not import `b`."""
    (project / ".importlinter").write_text(_IMPORTLINTER, encoding="utf-8")
    return project


@pytest.fixture
def tach_project(project: Path) -> Path:
    """The project with a `tach.toml` declaring `a` and `b` independent."""
    (project / "tach.toml").write_text(_TACH, encoding="utf-8")
    return project


@pytest.mark.asyncio
async def test_lint_imports_kept_contracts_is_not_an_error(lint_project: Path) -> None:
    """Kept contracts: the check ran and passed."""
    is_error, text = await call_tool(lint_project, "run_lint_imports_check", {})
    assert not is_error
    assert "=== PASSED ===" in text


@pytest.mark.asyncio
async def test_lint_imports_broken_contract_is_not_an_error(
    lint_project: Path,
) -> None:
    """A broken contract is a finding."""
    _write_a(lint_project, _A_IMPORTS_B)
    is_error, text = await call_tool(lint_project, "run_lint_imports_check", {})
    assert not is_error
    assert "BROKEN" in text


@pytest.mark.asyncio
async def test_lint_imports_syntax_error_is_not_an_error(lint_project: Path) -> None:
    """A syntax error in the checked package is reported, not a failed run."""
    _write_a(lint_project, _SYNTAX_ERROR)
    is_error, text = await call_tool(lint_project, "run_lint_imports_check", {})
    assert not is_error
    assert "Syntax error in" in text


@pytest.mark.asyncio
async def test_lint_imports_unknown_option_is_an_error(lint_project: Path) -> None:
    """lint-imports refusing its arguments means no check ran."""
    is_error, text = await call_tool(
        lint_project, "run_lint_imports_check", {"extra_args": ["--no-such-option"]}
    )
    assert is_error
    assert "--no-such-option" in text


@pytest.mark.asyncio
async def test_lint_imports_no_config_is_an_error(project: Path) -> None:
    """Without a config lint-imports checks nothing."""
    is_error, text = await call_tool(project, "run_lint_imports_check", {})
    assert is_error
    assert "Could not read any configuration" in text


@pytest.mark.asyncio
async def test_lint_imports_timeout_is_an_error(lint_project: Path) -> None:
    """A killed lint-imports run checked nothing."""
    with patch(
        "mcp_tools_py.code_checker_lint_imports.runners.execute_command",
        return_value=make_command_result(
            timed_out=True, execution_error="Process timed out after 5 seconds"
        ),
    ):
        is_error, text = await call_tool(lint_project, "run_lint_imports_check", {})
    assert is_error
    assert "lint-imports timed out after" in text


@pytest.mark.asyncio
async def test_tach_clean_project_is_not_an_error(tach_project: Path) -> None:
    """A clean project: tach ran and passed."""
    is_error, text = await call_tool(tach_project, "run_tach_check", {})
    assert not is_error
    assert "tach check passed" in text


@pytest.mark.asyncio
async def test_tach_boundary_violation_is_not_an_error(tach_project: Path) -> None:
    """An undeclared dependency is a finding."""
    _write_a(tach_project, _A_IMPORTS_B)
    is_error, text = await call_tool(tach_project, "run_tach_check", {})
    assert not is_error
    assert "UndeclaredDependency" in text


@pytest.mark.asyncio
async def test_tach_unparsable_module_is_not_an_error(tach_project: Path) -> None:
    """A module tach cannot parse arrives as a diagnostic, not a failed run."""
    _write_a(tach_project, _SYNTAX_ERROR)
    is_error, text = await call_tool(tach_project, "run_tach_check", {})
    assert not is_error
    assert "SkippedFileSyntaxError" in text


@pytest.mark.asyncio
async def test_tach_no_config_is_an_error(project: Path) -> None:
    """Without `tach.toml` tach checks nothing."""
    is_error, text = await call_tool(project, "run_tach_check", {})
    assert is_error
    assert "Configuration file not found" in text


@pytest.mark.asyncio
async def test_tach_timeout_is_an_error(tach_project: Path) -> None:
    """A killed tach run checked nothing."""
    timed_out = TachResult(
        "tach check timed out after 5 seconds.", -1, [], None, timed_out=True
    )
    with patch("mcp_tools_py.checker_tools.tach_tool.run_tach", return_value=timed_out):
        is_error, text = await call_tool(tach_project, "run_tach_check", {})
    assert is_error
    assert "tach check timed out after 5 seconds." in text


@pytest.mark.asyncio
async def test_tach_crash_without_output_is_an_error(tach_project: Path) -> None:
    """A non-zero exit with no output is a crash, not a verdict."""
    crashed = TachResult(None, 1, [], None)
    with patch("mcp_tools_py.checker_tools.tach_tool.run_tach", return_value=crashed):
        is_error, text = await call_tool(tach_project, "run_tach_check", {})
    assert is_error
    assert "tach check failed (exit code 1, no output)." in text
