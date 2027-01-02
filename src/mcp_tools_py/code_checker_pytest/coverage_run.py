"""One coverage run of pytest, from its temp folder to its finished result."""

import shutil
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from mcp_tools_py.code_checker_pytest.coverage import (
    coverage_args,
    read_coverage_report,
    read_fail_under,
)
from mcp_tools_py.code_checker_pytest.coverage_store import (
    CoverageRun,
    FinishedRun,
    finish_coverage_run,
    start_coverage_run,
)
from mcp_tools_py.code_checker_pytest.models import PytestReport
from mcp_tools_py.code_checker_pytest.verdict import RunVerdict


@dataclass(frozen=True)
class CoverageTarget:
    """The project a coverage run measures, and how it runs there."""

    project_dir: str
    interpreter: str
    test_folder: str | None
    coverage_source: list[str] | None
    sources: list[str]
    env_vars: dict[str, str] | None
    timeout_seconds: int


@dataclass(frozen=True)
class Selection:
    """Which tests a run selects: the line to show and the identity to save."""

    line: str
    identity: str


@dataclass
class CoverageSession:
    """A prepared coverage run.

    ``args`` and ``env`` hold only what coverage adds to the pytest call.
    """

    args: list[str]
    env: dict[str, str]
    run: CoverageRun

    def finish(self, report: PytestReport | None, verdict: RunVerdict) -> FinishedRun:
        """Save what the pytest run measured.

        Args:
            report: The parsed pytest report, if any.
            verdict: The verdict of the run.

        Returns:
            The finished run.
        """
        # Without a parsed report, JSON from import-time lines proves nothing.
        data = read_coverage_report(self.run.temp_dir) if report is not None else None
        return finish_coverage_run(self.run, data, report, verdict)


@contextmanager
def coverage_session(
    target: CoverageTarget,
    selection: Selection,
    *,
    combine: bool = False,
    keep_temp_files: bool = False,
) -> Iterator[CoverageSession]:
    """Prepare a coverage run in a temp folder that lasts as long as the block.

    Saved coverage data changes only through :meth:`CoverageSession.finish`, so
    a block left without calling it keeps the previous data.

    Args:
        target: The project to measure.
        selection: The test selection of the run.
        combine: Whether to merge the run with the saved runs.
        keep_temp_files: Whether to leave the temp folder behind.

    Yields:
        The session of the run.
    """
    temp_dir = tempfile.mkdtemp(prefix="pytest_cov_")
    try:
        args, env = coverage_args(target.sources, temp_dir)
        fail_under = read_fail_under(target.interpreter, target.project_dir)
        run = start_coverage_run(
            target.project_dir,
            temp_dir,
            target.test_folder,
            target.coverage_source,
            target.sources,
            fail_under,
            selection.line,
            selection.identity,
            target.interpreter,
            target.env_vars,
            target.timeout_seconds,
            combine=combine,
        )
        yield CoverageSession(args, env, run)
    finally:
        if not keep_temp_files:
            shutil.rmtree(temp_dir, ignore_errors=True)
