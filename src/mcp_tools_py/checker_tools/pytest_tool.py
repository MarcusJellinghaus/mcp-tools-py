"""Pytest MCP tool registration."""

import logging
from contextlib import AbstractContextManager, nullcontext
from dataclasses import replace
from typing import TYPE_CHECKING

from mcp_tools_py.code_checker_pytest.coverage import (
    no_report_message,
    selection_identity,
    selection_line,
)
from mcp_tools_py.code_checker_pytest.coverage_run import (
    CoverageSession,
    CoverageTarget,
    Selection,
    coverage_session,
)
from mcp_tools_py.code_checker_pytest.coverage_store import (
    FinishedRun,
    format_last_run,
)
from mcp_tools_py.code_checker_pytest.marker_hint import marker_notes
from mcp_tools_py.code_checker_pytest.models import SanitizedArgs
from mcp_tools_py.code_checker_pytest.pytest_config import (
    EffectiveConfig,
    addopts_notes,
    call_replaced_addopts_m,
    effective_config,
)
from mcp_tools_py.code_checker_pytest.report_extras import (
    flag_notes,
    has_tests,
    report_flags,
    report_tail,
)
from mcp_tools_py.code_checker_pytest.reporting import capture_kinds
from mcp_tools_py.code_checker_pytest.runners import check_code_with_pytest
from mcp_tools_py.code_checker_pytest.utils import sanitize_extra_args
from mcp_tools_py.code_checker_pytest.verdict import (
    PytestRun,
    RunStatus,
    run_is_tool_error,
)
from mcp_tools_py.log_utils import log_function_call
from mcp_tools_py.utils.project_config import resolve_coverage_source
from mcp_tools_py.utils.pytest_config_file import TOML_CONFIG_FILES
from mcp_tools_py.utils.report_budget import TOOL_CHARS, TOOL_LINES, bound_text
from mcp_tools_py.utils.target_paths import check_named_paths
from mcp_tools_py.utils.tool_wrapper import ToolFailure

if TYPE_CHECKING:
    from mcp_tools_py.checker_tools import CheckerTools
    from mcp_tools_py.utils.mcp_protocols import FastMCPProtocol

logger = logging.getLogger(__name__)

DIGEST_HINT = (
    "Use a smaller max_modules or narrow coverage_source to see the digest in full."
)

# Where an applied -m / -k comes from when the defaults chose it.
_DEFAULT_SOURCES = (*TOML_CONFIG_FILES, "-o", "PYTEST_ADDOPTS")


def _defaults_select(effective: EffectiveConfig) -> bool:
    """Return whether an applied ``-m`` or ``-k`` comes from the defaults.

    Args:
        effective: The effective config of the call.

    Returns:
        True when the effective ``-m`` or ``-k`` is non-empty and comes from
        ini ``addopts`` or ``PYTEST_ADDOPTS``.
    """
    return any(
        option is not None
        and option.value.strip() != ""
        and option.source in _DEFAULT_SOURCES
        for option in (effective.m, effective.k)
    )


def _defaults_may_explain(
    run: PytestRun, collect_only: bool, effective: EffectiveConfig
) -> bool:
    """Return whether the defaults could explain the result.

    Args:
        run: The result of check_code_with_pytest.
        collect_only: The call has ``--collect-only``.
        effective: The effective config of the call.

    Returns:
        True when the run failed or errored, deselected tests, found none, is
        suspicious (not under ``--collect-only``), may have deselected tests
        under pytest-xdist, or the call's ``-m`` replaced a default ``-m``.
    """
    status = run.verdict.status
    if status in (RunStatus.FAILED, RunStatus.ERROR):
        return True
    summary = run.report.summary if run.report is not None else None
    deselected = (summary.deselected if summary else 0) or 0
    collected = summary.collected if summary else 0
    if deselected or collected - deselected == 0:
        return True
    if status is RunStatus.SUSPICIOUS and not collect_only:
        return True
    # xdist does not relay pytest_deselected, so the report has no count.
    if effective.numprocesses and _defaults_select(effective):
        return True
    return call_replaced_addopts_m(effective)


def _config_problem_in_paths_note(
    effective: EffectiveConfig, test_paths_note: str | None
) -> bool:
    """Return whether the test-paths note already names the unread INI config.

    Args:
        effective: The effective config of the call.
        test_paths_note: The run's ``test_paths_note``.

    Returns:
        True when an INI file the project's config points to is not read and
        a test-paths note is present: every run then carries that file's
        problem there, so the "not read" line would repeat it.  A ``-c``
        file other than the project's INI file keeps its own line.
    """
    config = effective.config
    return (
        bool(test_paths_note)
        and effective.not_read is not None
        and config is not None
        and effective.not_read == config.not_read
    )


def build_pytest_reply(
    checker_tools: "CheckerTools",
    run: PytestRun,
    sanitized: SanitizedArgs,
    effective: EffectiveConfig,
    finished: FinishedRun | None,
    max_modules: int,
) -> str:
    """Build the reply text of a pytest run.

    Args:
        checker_tools: Formats the main result of the run.
        run: The result of check_code_with_pytest.
        sanitized: The sanitized ``extra_args`` of the call.
        effective: The effective config of the call, as the run used it.
        finished: The finished coverage run; None without coverage.
        max_modules: How many modules the coverage digest details.

    Returns:
        The notes, the result with its report sections and the coverage digest.
    """
    report = run.report

    # The digest is built first so the failure section gets what is left
    digest: str | None = None
    if finished is not None:
        digest = finished.digest(max_modules)
        if digest is None:
            digest = no_report_message(finished.outcome["failed_collectors"])
        digest = "\n".join([digest, *finished.notes])

    # Digest and failures share the per-tool budget, so the guard never cuts them
    max_lines, max_chars = TOOL_LINES, TOOL_CHARS
    if digest is not None:
        digest = bound_text(digest, TOOL_LINES // 2, TOOL_CHARS // 2, hint=DIGEST_HINT)
        max_lines -= digest.count("\n") + 1
        max_chars -= len(digest)

    # Always show detailed failure output
    flags = report_flags(effective)
    result = checker_tools._format_pytest_result_with_details(
        run,
        show_details=True,
        show_output=sanitized.show_output,
        collect_only=sanitized.collect_only,
        max_lines=max_lines,
        max_chars=max_chars,
        capture=capture_kinds(flags.show_capture),
    )

    # The report sections and the hint get what the main reply left
    with_tests = has_tests(report, sanitized.collect_only)
    if with_tests and report is not None:
        tail = report_tail(
            report,
            flags,
            max_lines - result.count("\n") - 2,
            max_chars - len(result) - 2,
        )
        if tail:
            result = f"{result}\n\n{tail}"

    # Prepend the workers, defaults, marker, test-paths and deduplication notes
    # so LLM can self-correct
    test_paths_note = run.test_paths_note
    top = (
        addopts_notes(effective)
        if _defaults_may_explain(run, sanitized.collect_only, effective)
        and not _config_problem_in_paths_note(effective, test_paths_note)
        else []
    )
    top += marker_notes(
        effective,
        run.exit_code,
        run.failure.marker_error if run.failure else None,
    )
    if with_tests:
        top += flag_notes(flags)
    notes = [
        *([run.workers_note] if run.workers_note else []),
        *top,
        *([test_paths_note] if test_paths_note else []),
        *sanitized.notes,
    ]
    if notes:
        notes_text = "\n".join(notes)
        result = f"{notes_text}\n\n{result}"
    if digest is not None:
        result = f"{result}\n\n{digest}"
    return result


def register(mcp: "FastMCPProtocol", checker_tools: "CheckerTools") -> None:
    """Register the pytest checker tool."""
    context = checker_tools.context

    @mcp.tool()
    @log_function_call
    def run_pytest_check(
        markers: list[str] | None = None,
        extra_args: list[str] | None = None,
        env_vars: dict[str, str] | None = None,
        timeout_seconds: int | None = None,
        coverage: bool = False,
        coverage_source: list[str] | None = None,
        max_modules: int = 10,
        use_last_coverage_run: bool = False,
        combine_with_previous: bool = False,
    ) -> str:
        """Run pytest on the project code and generate smart prompts for LLMs.

        Args:
            markers: Optional list of pytest markers to filter tests. Examples: ['slow', 'integration']
                Entries are joined with `and`. The result replaces an `-m` from
                the project's `addopts` as a whole expression, it is not added
                to it. Check the markers the project registers (`markers` in
                `[tool.pytest.ini_options]` / `[tool.pytest]` in
                `pyproject.toml`, or `[pytest]` in `pytest.toml`) before using
                `-m`; a wrong name is reported when the run fails. Skip
                integration tests the current task doesn't affect, e.g.
                markers=["not integration"].
            extra_args: Optional list of additional pytest arguments for flexible test selection.
                       Examples: ['tests/test_file.py::test_function']
                       Use -v/-vv/-vvv in extra_args to control verbosity.
                       See "Flexible Test Selection" and "Report Flags" below.
                The project's `addopts` apply first (e.g. `-n auto`), so don't
                add them again. extra_args=["-o", "addopts="] runs without them.
                A later `-m` here replaces the `addopts` `-m`.
                The worker count of `-n auto` follows `[mcp_tools_py] pytest_workers`
                in `~/.mcp_coder/config.toml` (see docs/user-config.md); `-n auto`
                here does not bypass it, a numeric `-n N` does.
            env_vars: Optional dictionary of environment variables for the subprocess.
                `PYTEST_ADDOPTS` from the environment also applies;
                env_vars={"PYTEST_ADDOPTS": ""} clears it (`-o addopts=` does not).
            timeout_seconds: Maximum seconds to wait for the test run. Overrides the
                configured limit for this call. Must be a positive integer.
                Defaults to `[tool.mcp-tools-py]` config, then `--check-timeout`,
                then 300.
            coverage: Measure coverage with pytest-cov (must be installed in the
                project's environment) and append a digest to the reply: total,
                a per-package table, modules ranked by missing statements with
                per-function line ranges, modules with nothing covered, and the
                test selection the numbers come from. The project's `fail_under` is not
                applied. Exclude code with coverage's own `omit` setting or
                `# pragma: no cover`.
            coverage_source: Directories to measure. Defaults to the project's
                source directories from pyproject.toml, excluding test paths.
                With use_last_coverage_run, directories to narrow the digest to;
                anything outside what was measured is refused.
            max_modules: How many modules the coverage digest's gap ranking
                details; 0 shows only the overview (default: 10).
            use_last_coverage_run: Run no tests and return the digest of the last
                coverage run; fails with "stale — rerun" when a Python file in
                scope has changed since. Only coverage_source and max_modules can
                be combined with it; other arguments are refused.
            combine_with_previous: Merge this coverage run with the saved runs, so
                the digest covers every selection; requires coverage=True. A rerun
                of an identical selection replaces its earlier data. When a Python
                file in scope or coverage_source changed, or the merge fails, the
                saved runs are discarded and the reply says so. A run with no
                report leaves them unchanged.

        Returns:
            The pytest result text: counts, failing tests, collection errors and,
            with coverage, the digest.

        Raises:
            ToolFailure: the run could not deliver: pytest or a required plugin
                missing, refused arguments, a coverage_source that is not a
                folder, no report (no tests, unknown option, missing path),
                interruption, tests collected without outcomes, no saved or a
                stale coverage run, or coverage=True without coverage data
                when tests passed or --collect-only ran.

        Flexible Test Selection:
            Use extra_args to run specific tests or control pytest behavior:

            # Specific tests
            extra_args=["tests/test_math.py::test_addition"]
            extra_args=["tests/test_auth.py"]  # Entire file
            extra_args=["-k", "calculation"]  # Pattern matching

            # Output control
            extra_args=["--tb=short"]  # Short tracebacks
            extra_args=["-vvv"]  # Maximum verbosity

            # Execution control
            extra_args=["-x"]  # Stop on first failure

        Report Flags:
            By default the reply shows counts (incl. `⚠️ Warnings: N`) and at
            most one hint line; failing-test blocks include log records.
            pytest's own flags add detail, also in combined groups (`-svrw`):

            extra_args=["--durations=5"]  # Slowest test stages; 0 = all
            extra_args=["--durations-min=0"]  # Default here is a fixed 0.005 s
            extra_args=["-rs"]  # Skip reasons, folded like pytest
            extra_args=["-rw"]  # Warnings grouped, with count and first location
            extra_args=["-ra"]  # Skip reasons and warnings (same for -rA)
            extra_args=["--show-capture=log"]  # no|stdout|stderr|log|all, failing blocks only
            extra_args=["-s"]  # Passing tests' stdout, stderr and log records

            Deviations from pytest: warnings are counted only unless `-rw`;
            `-ra`/`-rA` include `w`, with no implicit `w` otherwise; unsupported
            letters (`x`, `X`, `p`, `P`, unknown ones) get a "no effect" note.
            `--disable-warnings` drops the `-rw` section; the count stays.
            `--log-level=INFO` / `DEBUG` records more than WARNING+ (the
            default); `-p no:warnings` empties the warning list.

            Snapshot baselines: run with extra_args=["--snapshot-update"], then
            check `git status` for the rewritten baselines.

            Known limits: `-r` / `--durations` set in `pytest.ini`, `tox.ini` or
            `-c` files are not read; short options of unknown plugins in combined
            groups are not recognised; collect-time warnings repeat once per xdist
            worker, and the first warning location varies under xdist; with
            `-p no:logging`, log records carry no tracebacks; module skips through a
            shared helper count differently under `-n 0` and `-n N`; other
            terminal-only flags (`--setup-show`, `--fixtures`, ...) show nothing.

        Examples:
            # Standard CI run
            run_pytest_check()

            # Debug specific test with verbose output
            run_pytest_check(
                extra_args=["tests/test_math.py::test_calculation", "-vvv"]
            )

            # Integration test run
            run_pytest_check(markers=["integration"])

            # Skip integration tests
            run_pytest_check(markers=["not integration"])

            # Run without the project's addopts
            run_pytest_check(extra_args=["-o", "addopts="])

            # Coverage digest for the full suite
            run_pytest_check(coverage=True)

            # Drill into the last coverage run without rerunning tests
            run_pytest_check(use_last_coverage_run=True, coverage_source=["src/pkg"])

            # Add a second selection to the last coverage run
            run_pytest_check(
                coverage=True,
                combine_with_previous=True,
                extra_args=["tests/test_other.py"],
            )
        """
        if use_last_coverage_run:
            conflicts = [
                name
                for name, given in (
                    ("markers", bool(markers)),
                    ("extra_args", bool(extra_args)),
                    ("env_vars", bool(env_vars)),
                    ("timeout_seconds", timeout_seconds is not None),
                    ("combine_with_previous", combine_with_previous),
                    ("coverage", coverage),
                )
                if given
            ]
            if conflicts:
                raise ToolFailure(
                    "Error: use_last_coverage_run=True cannot be used with: "
                    f"{', '.join(conflicts)}."
                )
            return format_last_run(
                str(context.project_dir), coverage_source, max_modules
            )

        if combine_with_previous and not coverage:
            raise ToolFailure(
                "Error: combine_with_previous=True requires coverage=True."
            )

        if not context.is_tool_available("pytest"):
            raise ToolFailure(context.unavailable_message("pytest"))

        required = ("pytest-json-report", *(("pytest-cov",) if coverage else ()))
        for name in required:
            if not context.is_distribution_available(name):
                raise ToolFailure(context.unavailable_message(name))

        project_dir = str(context.project_dir)
        interpreter = str(context.environment.interpreter)
        workers_note: str | None = None
        try:
            sources: list[str] = []
            if coverage:
                check_named_paths(
                    project_dir, coverage_source, "coverage_source", folders_only=True
                )
                resolved = resolve_coverage_source(project_dir, coverage_source)
                if isinstance(resolved, str):
                    raise ToolFailure(resolved)
                sources = resolved

            logger.info(
                "Starting pytest check",
                extra={
                    "project_dir": str(context.project_dir),
                    "test_folder": context.test_folder,
                    "markers": markers,
                    "extra_args": extra_args,
                },
            )

            # Sanitize extra_args: deduplicate flags, extract verbosity
            sanitized = sanitize_extra_args(
                extra_args, markers, project_dir=project_dir
            )

            # Log any deduplication notes
            for note in sanitized.notes:
                logger.info("extra_args sanitized", extra={"note": note})

            effective = effective_config(
                project_dir, markers, sanitized.cleaned_args, env_vars
            )

            run_timeout = context.resolve_timeout("pytest", timeout_seconds)
            session_context: AbstractContextManager[CoverageSession | None] = (
                nullcontext()
            )
            if coverage:
                session_context = coverage_session(
                    CoverageTarget(
                        project_dir=project_dir,
                        interpreter=interpreter,
                        test_folder=context.test_folder,
                        coverage_source=coverage_source,
                        sources=sources,
                        env_vars=env_vars,
                        timeout_seconds=run_timeout,
                    ),
                    Selection(
                        line=selection_line(effective, sanitized.path_args),
                        identity=selection_identity(
                            markers,
                            effective,
                            sanitized.cleaned_args,
                            sanitized.path_args,
                            env_vars,
                        ),
                    ),
                    combine=combine_with_previous,
                    keep_temp_files=context.keep_temp_files,
                )

            finished: FinishedRun | None = None
            with session_context as session:
                run_args = sanitized.cleaned_args
                run_env = env_vars
                if session is not None:
                    run_args = run_args + session.args
                    run_env = {**(env_vars or {}), **session.env}

                # Run pytest
                run = check_code_with_pytest(
                    project_dir=project_dir,
                    test_folder=context.test_folder,
                    python_executable=interpreter,
                    markers=markers,
                    verbosity=sanitized.verbosity,
                    extra_args=run_args,
                    env_vars=run_env,
                    venv_bin=str(context.environment.bin_dir),
                    keep_temp_files=context.keep_temp_files,
                    skip_default_test_folder=sanitized.has_path_args,
                    timeout_seconds=run_timeout,
                    effective=effective,
                )
                workers_note = run.workers_note
                if run.workers_serial:
                    # A run sized to serial reports like one without -n.
                    effective = replace(effective, numprocesses=False)

                verdict = run.verdict
                report = run.report
                if session is not None:
                    finished = session.finish(report, verdict)

            result = build_pytest_reply(
                checker_tools, run, sanitized, effective, finished, max_modules
            )

            if report is not None and verdict.status in (
                RunStatus.PASSED,
                RunStatus.FAILED,
            ):
                logger.info(
                    "Pytest execution completed",
                    extra={
                        "passed": report.summary.passed or 0,
                        "failed": report.summary.failed or 0,
                        "errors": report.summary.error or 0,
                        "duration": report.duration or 0,
                        "status": verdict.status.value,
                    },
                )
            elif report is not None and verdict.status is RunStatus.SUSPICIOUS:
                logger.warning(
                    "Pytest run reported no outcomes",
                    extra={"collected": report.summary.collected or 0},
                )
            else:
                logger.error(
                    "Pytest execution failed",
                    extra={
                        "problems": verdict.problems,
                        "exit_code": verdict.exit_code,
                    },
                )

            has_data = finished is not None and finished.has_coverage_data
            if run_is_tool_error(
                run,
                collect_only=sanitized.collect_only,
                coverage_requested=coverage,
                has_coverage_data=has_data,
            ):
                raise ToolFailure(result)
            return result

        except ToolFailure:
            raise
        except Exception as e:
            error_msg = f"Unexpected error running pytest: {type(e).__name__}: {e}"
            logger.error(
                "Pytest check failed",
                extra={
                    "error": str(e),
                    "error_type": type(e).__name__,
                    "project_dir": project_dir,
                },
            )
            raise ToolFailure(
                f"{workers_note}\n\n{error_msg}" if workers_note else error_msg
            ) from e
