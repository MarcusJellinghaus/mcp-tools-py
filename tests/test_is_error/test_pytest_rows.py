"""isError rows of run_pytest_check, through a real client session."""

import importlib.util
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from tests._coverage_project import _write_project
from tests.test_is_error._session import call_tool

_NO_COVERAGE = "Coverage report was not produced."
_READ_COVERAGE = "mcp_tools_py.code_checker_pytest.coverage_run.read_coverage_report"
_BROKEN = "import module_that_does_not_exist\n"

needs_cov = pytest.mark.skipif(
    importlib.util.find_spec("pytest_cov") is None,
    reason="pytest-cov is not installed",
)
needs_xdist = pytest.mark.skipif(
    importlib.util.find_spec("xdist") is None,
    reason="pytest-xdist is not installed",
)


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A src-layout project `pkg` with one passing test in `tests/test_mod.py`."""
    _write_project(tmp_path)
    return tmp_path


async def _pytest(project: Path, **args: Any) -> tuple[bool, str]:
    return await call_tool(project, "run_pytest_check", args)


@pytest.mark.asyncio
async def test_passing_run_is_not_an_error(project: Path) -> None:
    """Passing tests: pytest ran and delivered."""
    is_error, text = await _pytest(project)
    assert not is_error
    assert "Passed: 1" in text


@pytest.mark.asyncio
async def test_failing_test_is_not_an_error(project: Path) -> None:
    """A failing test is a finding."""
    (project / "tests" / "test_fail.py").write_text("def test_x():\n    assert False\n")
    is_error, text = await _pytest(project)
    assert not is_error
    assert "test_fail.py::test_x" in text


@pytest.mark.asyncio
async def test_collection_error_is_not_an_error(project: Path) -> None:
    """A module that fails to import beside a good one is a finding."""
    (project / "tests" / "test_broken.py").write_text(_BROKEN)
    is_error, text = await _pytest(project)
    assert not is_error
    assert "module_that_does_not_exist" in text


@pytest.mark.asyncio
async def test_no_tests_is_an_error(project: Path) -> None:
    """Exit 5: nothing was checked."""
    is_error, text = await _pytest(project, extra_args=["-k", "nomatch"])
    assert is_error
    assert "No Tests Found" in text


@pytest.mark.asyncio
async def test_unknown_option_is_an_error(project: Path) -> None:
    """pytest refusing its arguments ran nothing."""
    is_error, text = await _pytest(project, extra_args=["--no-such-option"])
    assert is_error
    assert "--no-such-option" in text


@pytest.mark.asyncio
async def test_missing_path_is_an_error(project: Path) -> None:
    """A path that does not exist ran nothing."""
    is_error, text = await _pytest(project, extra_args=["missing_dir"])
    assert is_error
    assert "missing_dir" in text


@pytest.mark.asyncio
async def test_collect_only_is_not_an_error(project: Path) -> None:
    """--collect-only runs no test by design."""
    is_error, text = await _pytest(project, extra_args=["--collect-only"])
    assert not is_error
    assert "tests/test_mod.py::test_covered" in text


@needs_cov
@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("workers", "no_report"),
    [
        pytest.param(["-n", "0"], True, id="serial"),
        pytest.param(["-n", "2"], False, id="xdist", marks=needs_xdist),
    ],
)
async def test_coverage_with_collection_error_is_not_an_error(
    project: Path, workers: list[str], no_report: bool
) -> None:
    """The collection error explains missing coverage data."""
    (project / "tests" / "test_broken.py").write_text(_BROKEN)
    is_error, text = await _pytest(project, coverage=True, extra_args=workers)
    assert not is_error
    assert "module_that_does_not_exist" in text
    if no_report:
        assert _NO_COVERAGE in text


@needs_cov
@pytest.mark.asyncio
async def test_coverage_without_data_after_passing_run_is_an_error(
    project: Path,
) -> None:
    """Tests passed but the coverage asked for is missing."""
    with patch(_READ_COVERAGE, return_value=None):
        is_error, text = await _pytest(project, coverage=True)
    assert is_error
    assert "Passed: 1" in text
    assert _NO_COVERAGE in text


@needs_cov
@pytest.mark.asyncio
async def test_coverage_without_data_with_collect_only_is_an_error(
    project: Path,
) -> None:
    """--collect-only gives no coverage, so coverage=True could not deliver."""
    with patch(_READ_COVERAGE, return_value=None):
        is_error, text = await _pytest(
            project, coverage=True, extra_args=["--collect-only"]
        )
    assert is_error
    assert "tests/test_mod.py::test_covered" in text
    assert _NO_COVERAGE in text


@needs_cov
@pytest.mark.asyncio
async def test_coverage_passing_run_is_not_an_error(project: Path) -> None:
    """A passing coverage run with data delivered the digest."""
    is_error, text = await _pytest(project, coverage=True)
    assert not is_error
    assert "stmts" in text


@needs_cov
@pytest.mark.asyncio
async def test_missing_coverage_source_is_an_error(project: Path) -> None:
    """A coverage_source folder that does not exist is refused."""
    is_error, text = await _pytest(project, coverage=True, coverage_source=["missing"])
    assert is_error
    assert "coverage_source not found or not a folder: missing" in text


@needs_cov
@pytest.mark.asyncio
async def test_package_name_as_coverage_source_is_an_error(project: Path) -> None:
    """A package name is not a folder path."""
    is_error, text = await _pytest(project, coverage=True, coverage_source=["pkg"])
    assert is_error
    assert (
        "coverage_source not found or not a folder: pkg; name a folder path "
        "(package names are not accepted)."
    ) in text


@needs_cov
@pytest.mark.asyncio
async def test_empty_coverage_source_is_an_error(project: Path) -> None:
    """An empty list names nothing to measure."""
    is_error, text = await _pytest(project, coverage=True, coverage_source=[])
    assert is_error
    assert "coverage_source must not be empty" in text


@pytest.mark.asyncio
async def test_reuse_without_saved_run_is_an_error(project: Path) -> None:
    """Nothing saved: no digest to return."""
    is_error, text = await _pytest(project, use_last_coverage_run=True)
    assert is_error
    assert "No saved coverage run" in text


@needs_cov
@pytest.mark.asyncio
async def test_reuse_with_refused_narrowing_is_an_error(project: Path) -> None:
    """Narrowing to a folder that was not measured gives no numbers."""
    is_error, _ = await _pytest(project, coverage=True)
    assert not is_error

    is_error, text = await _pytest(
        project, use_last_coverage_run=True, coverage_source=["tests"]
    )
    assert is_error
    assert "'tests'" in text


@pytest.mark.asyncio
async def test_combine_without_coverage_is_an_error(project: Path) -> None:
    """combine_with_previous has nothing to merge without coverage."""
    is_error, text = await _pytest(project, combine_with_previous=True)
    assert is_error
    assert "combine_with_previous=True requires coverage=True." in text
