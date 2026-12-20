"""PythonToolkit: the mcp-coder entry point for Python projects.

Registered under the ``mcp_coder.toolkits`` entry-point group so mcp-coder
discovers and runs it without naming any of mcp-tools-py's other modules.
``run`` calls the existing runners/parsers directly — never the
``checker_tools/*`` MCP tool functions, which format LLM-facing prose
instead of returning structured data.
"""

import os
import re
import shutil
import tempfile
from dataclasses import replace
from pathlib import Path

from mcp_coder_utils.toolkit import (
    ActionRequest,
    ActionResult,
    Finding,
    Toolkit,
    ToolkitInfo,
    VerifyItem,
)

from mcp_tools_py.code_checker_pytest.coverage import (
    coverage_args,
    format_coverage_digest,
    read_coverage_report,
    read_fail_under,
    selection_identity,
    selection_line,
)
from mcp_tools_py.code_checker_pytest.coverage_store import (
    CoverageRun,
    FinishedRun,
    finish_coverage_run,
    start_coverage_run,
)
from mcp_tools_py.code_checker_pytest.models import PytestReport
from mcp_tools_py.code_checker_pytest.pytest_config import (
    EffectiveConfig,
    effective_config,
)
from mcp_tools_py.code_checker_pytest.runners import check_code_with_pytest
from mcp_tools_py.code_checker_pytest.verdict import RunVerdict
from mcp_tools_py.formatter.runner import (
    resolve_steps,
    run_format_code,
    step_tool,
    validate_steps,
)
from mcp_tools_py.toolkit_checks import (
    _CHECK_DEPTHS,
    _result_from_findings,
    _run_check,
)
from mcp_tools_py.toolkit_pytest import (
    EXTERNAL_MARKERS_KEY,
    collect_marks,
    diagnose_group,
    pytest_action_result,
    resolve_excluded_markers,
    run_unattended,
    unattended_groups,
    unattended_instructions,
    unregistered_items,
)
from mcp_tools_py.toolkit_summaries import (
    _last_line,
    _named,
    _one_line,
    timeout_text,
)
from mcp_tools_py.utils.cpu_workers import workers_verify
from mcp_tools_py.utils.environment_info import TOOL_MODULES
from mcp_tools_py.utils.project_config import (
    resolve_coverage_source,
    resolve_target_directories,
)
from mcp_tools_py.utils.python_environment import PythonEnvironment
from mcp_tools_py.utils.subprocess_runner import execute_command
from mcp_tools_py.utils.tool_context import ToolContext

# This is the single home of the list.
UNATTENDED_EXCLUDED_MARKERS: list[str] = [
    "not claude_cli_integration",
    "not copilot_cli_integration",
    "not langchain_integration",
    "not llm_integration",
    "not jenkins_integration",
    "not install_integration",
]
# Stops --strict-markers projects rejecting marker names they don't register.
# On pytest 8 it has no effect: a test carrying an unregistered mark still fails
# collection under --strict-markers.
_STRICT_MARKERS_OFF: list[str] = ["-o", "strict_markers=false"]
_LONG_TEST_TIMEOUT = 1800  # seconds; test@standard, @unattended and @full
# One line per marker in `pytest --markers`: "@pytest.mark.<name>[(<args>)]: <desc>"
_MARKER_LINE = re.compile(r"^@pytest\.mark\.([^(:\s]+)", re.MULTILINE)
_MARKER_READ_FAILED = "Could not read the project's pytest markers"
_PYTEST_COV_NOTE = (
    "pytest-cov is not installed in the project environment; "
    "only the `full` test depth needs it."
)

_FIX_CHECK_PROMPT = """\
Fix the findings reported by the checkers in the output below \
(type checker, linter or other static checks).

Fix only the reported findings - do not make unnecessary changes to the code.

For each finding:
1. Read the message and the code it points at
2. Fix the cause in the code rather than silencing the checker

Keep changes minimal and focused.

Expected output: Code changes that resolve all reported findings while maintaining functionality.
"""

_FIX_TEST_PROMPT = """\
Fix the failing tests named in the output below.

For each failure, find the cause and fix whichever is wrong - the code or the test.
Keep changes minimal and focused; do not change unrelated code or tests.

Re-run only the failing tests named in the output to confirm the fix, not the whole suite.

Expected output: Code or test changes that make the failing tests pass while maintaining functionality.
"""


def _build_context(project_dir: Path) -> ToolContext:
    """Build the ToolContext PythonToolkit runs its actions against.

    The project environment comes from VIRTUAL_ENV when it is set and
    non-empty, else from sys.executable: mcp-coder can run from its own tool
    env, while the shell's activated venv is the project's. A VIRTUAL_ENV
    without an interpreter is an error, never a fallback. `tool_environment`
    keeps its sys.executable default.

    Returns:
        A context over the resolved project Python environment.

    Raises:
        FileNotFoundError: VIRTUAL_ENV is set but has no interpreter; the
            message names VIRTUAL_ENV.
    """
    venv = os.environ.get("VIRTUAL_ENV")
    if not venv:
        return ToolContext(
            project_dir=project_dir, environment=PythonEnvironment.resolve()
        )
    try:
        environment = PythonEnvironment.resolve(venv_path=venv)
    except FileNotFoundError as exc:
        raise FileNotFoundError(
            f"VIRTUAL_ENV is set to {venv}, but it has no Python interpreter. "
            "Activate the project's environment or unset VIRTUAL_ENV."
        ) from exc
    return ToolContext(project_dir=project_dir, environment=environment)


def _tool_item(context: ToolContext, tool: str) -> VerifyItem:
    """Report whether `tool` is available in `context`.

    Returns:
        An "ok" VerifyItem, or an "error" one carrying the standard
        "tool not available" message.
    """
    ok = context.is_tool_available(tool)
    return VerifyItem(
        name=tool,
        status="ok" if ok else "error",
        message="" if ok else context.unavailable_message(tool),
    )


def _distribution_items(context: ToolContext) -> list[VerifyItem]:
    """Report whether the pytest plugins the test action needs are installed.

    Returns:
        A "pytest-json-report" item ("ok" or "error" with the standard
        message) and a "pytest-cov" item ("ok" or "warning"); both are "ok"
        when the environment probe fails.
    """
    json_ok = context.is_distribution_available("pytest-json-report")
    cov_ok = context.is_distribution_available("pytest-cov")
    return [
        VerifyItem(
            name="pytest-json-report",
            status="ok" if json_ok else "error",
            message=""
            if json_ok
            else context.unavailable_message("pytest-json-report"),
        ),
        VerifyItem(
            name="pytest-cov",
            status="ok" if cov_ok else "warning",
            message="" if cov_ok else _PYTEST_COV_NOTE,
        ),
    ]


def _with_note(result: ActionResult, note: str | None) -> ActionResult:
    """Prepend `note` to the summary of `result`.

    Returns:
        `result`, its summary led by `note` and a blank line when `note` is set.
    """
    if note:
        result.summary = f"{note}\n\n{result.summary}"
    return result


def _marker_read_error(summary: str, message: str) -> ActionResult:
    """The result of a failed marker read.

    Returns:
        status="error" with the one-line `summary`; `raw` holds `message`,
        the full text `verify` shows in its "marker groups" item.
    """
    return ActionResult(status="error", summary=summary, raw=message)


def _registered_markers(context: ToolContext) -> list[str] | ActionResult:
    """Names of the markers registered in the project, read via `pytest --markers`.

    Returns:
        The marker names, or an "error" ActionResult when the list can't be
        read: timeout, run failure, non-zero exit, or exit 0 with no marker
        lines (pytest's built-in markers always print, so no lines means the
        output wasn't understood). Its summary is one line naming pytest (on
        a timeout, the limit and its source); its `raw` is the full message,
        led by `_MARKER_READ_FAILED`.
    """
    timeout_seconds = context.resolve_timeout("pytest")
    # Same PATH as the real run's venv_bin, so conftest.py loads alike.
    venv_bin = str(context.environment.bin_dir)
    result = execute_command(
        [
            str(context.environment.interpreter),
            "-m",
            "pytest",
            "--markers",
            "--color=no",
            # Same rootdir as the real run, so both find the same config.
            "--rootdir",
            str(context.project_dir),
        ],
        cwd=str(context.project_dir),
        timeout_seconds=timeout_seconds,
        env={"PATH": f"{venv_bin}{os.pathsep}{os.environ.get('PATH', '')}"},
    )
    if result.timed_out:
        message = f"{_MARKER_READ_FAILED}: timed out after {timeout_seconds} seconds."
        return _marker_read_error(
            f"pytest (marker read) {timeout_text(context, 'pytest')}", message
        )
    if result.execution_error:
        message = f"{_MARKER_READ_FAILED}: {result.execution_error}"
        return _marker_read_error(_named("pytest", message), message)
    if result.return_code != 0:
        output = (result.stderr or result.stdout).strip()
        tail = "\n".join(output.splitlines()[-20:])
        cause = f"{_MARKER_READ_FAILED}: exit code {result.return_code}"
        last = _last_line(output)
        return _marker_read_error(
            _named("pytest", f"{cause} - {last}" if last else cause),
            f"{cause}\n{tail}",
        )
    names = [name.strip() for name in _MARKER_LINE.findall(result.stdout)]
    if names:
        return names
    message = f"{_MARKER_READ_FAILED}: no marker lines in the output."
    return _marker_read_error(_named("pytest", message), message)


def _marker_group_items(
    context: ToolContext, excluded: list[str], check_registered: bool
) -> list[VerifyItem]:
    """Report the `test@unattended` integration groups that select no tests.

    Args:
        context: The project's tool context.
        excluded: The effective `test@unattended` filter entries.
        check_registered: Whether to warn about `excluded` names the project
            does not register; only for a configured list, so the default
            list never warns.

    Returns:
        A "warning" item `external-markers` naming the unregistered names when
        `check_registered` is set and any exist; one "warning" item
        `marker:<name>` per empty group, carrying the `diagnose_group`
        message; one "warning" item `marker groups` when the markers can't
        be read or collected; nothing more when pytest is unavailable, no
        integration group exists, or every group selects tests.
    """
    if not context.is_tool_available("pytest"):
        return []
    names = _registered_markers(context)
    if isinstance(names, ActionResult):
        return [
            VerifyItem(name="marker groups", status="warning", message=names.raw or "")
        ]
    warning = unregistered_items(excluded, names) if check_registered else []
    groups = unattended_groups(names, excluded)
    integration = [name for name, _ in groups[1:]]
    if not integration:
        return warning
    marks = collect_marks(context, integration, _STRICT_MARKERS_OFF)
    if isinstance(marks, str):
        return warning + [
            VerifyItem(name="marker groups", status="warning", message=marks)
        ]
    return warning + [
        VerifyItem(name=f"marker:{name}", status="warning", message=message)
        for i, name in enumerate(integration)
        if (message := diagnose_group(name, integration[:i], excluded, marks))
    ]


def _run_test(
    context: ToolContext, depth: str, excluded: list[str] | str
) -> ActionResult:
    """Run pytest at `depth` and map the outcome onto an ActionResult.

    `full` additionally measures coverage, saves or clears the saved coverage
    data, and sets `raw` to the digest (mirroring
    `run_pytest_check(coverage=True)`); a `fail_under` miss is informational
    only and never changes `status`.

    `quick` excludes every registered marker whose name ends in
    `integration`, read via `_registered_markers`; with none registered it
    runs unfiltered. `unattended` runs one pytest invocation per marker
    group, see `run_unattended`. A failed marker read is `error`, never an
    unfiltered run.

    Every depth but `quick` defaults the pytest timeout to
    `_LONG_TEST_TIMEOUT` (per group at `unattended`); `pytest-timeout` and
    `check-timeout` in `[tool.mcp-tools-py]` still win.

    Args:
        context: The project and its Python environment.
        depth: The declared depth of the `test` action.
        excluded: `resolve_excluded_markers` output; only `unattended` uses
            it, an error message there is returned as `error` before any run.

    Returns:
        "error" if pytest, pytest-json-report or (at `full`) pytest-cov
        is unavailable, `unattended` has an invalid `excluded`, or
        `quick`/`unattended` can't read the registered
        markers; `run_unattended`'s merged result at `unattended`;
        otherwise the `pytest_action_result` mapping of the run, led by
        the workers and test-paths notes; an `error` or `skipped` summary
        stays one line, its headline followed by the notes, joined by "; ".
    """
    if not context.is_tool_available("pytest"):
        return ActionResult(
            status="error", summary=context.unavailable_message("pytest")
        )
    required = ["pytest-json-report", *(["pytest-cov"] if depth == "full" else [])]
    for name in required:
        if not context.is_distribution_available(name):
            return ActionResult(
                status="error", summary=context.unavailable_message(name)
            )
    if depth != "quick":
        context = replace(context, toolkit_default_timeout=_LONG_TEST_TIMEOUT)
    if depth == "unattended":
        if isinstance(excluded, str):
            return ActionResult(status="error", summary=excluded)
        names = _registered_markers(context)
        if isinstance(names, ActionResult):
            return names
        groups = unattended_groups(names, excluded)
        return run_unattended(context, groups, _STRICT_MARKERS_OFF, excluded)

    project_dir = str(context.project_dir)
    interpreter = str(context.environment.interpreter)
    markers: list[str] | None = None
    if depth == "quick":
        names = _registered_markers(context)
        if isinstance(names, ActionResult):
            return names
        markers = [f"not {n}" for n in names if n.endswith("integration")] or None

    extra_args: list[str] = []
    env_vars: dict[str, str] = {}
    fail_under: float | None = None
    temp_dir: str | None = None
    coverage_run: CoverageRun | None = None
    effective: EffectiveConfig | None = None
    try:
        if depth == "full":
            sources = resolve_coverage_source(project_dir, None, hint=False)
            if isinstance(sources, str):
                return ActionResult(status="error", summary=_named("pytest", sources))
            temp_dir = tempfile.mkdtemp(prefix="pytest_cov_")
            cov_args, cov_env = coverage_args(sources, temp_dir)
            extra_args.extend(cov_args)
            env_vars = cov_env
            fail_under = read_fail_under(interpreter, project_dir)
            effective = effective_config(project_dir, markers, [], None)
            coverage_run = start_coverage_run(
                project_dir,
                temp_dir,
                context.test_folder,
                None,
                sources,
                fail_under,
                selection_line(effective, []),
                selection_identity(markers, effective, [], [], None),
                interpreter,
                None,
                context.resolve_timeout("pytest"),
            )

        result = check_code_with_pytest(
            project_dir,
            python_executable=interpreter,
            test_folder=context.test_folder,
            markers=markers,
            extra_args=extra_args or None,
            env_vars=env_vars or None,
            venv_bin=str(context.environment.bin_dir),
            keep_temp_files=context.keep_temp_files,
            timeout_seconds=context.resolve_timeout("pytest"),
            effective=effective,
        )

        # The workers note first, then the test paths note.
        notes = [result.get("workers_note"), result.get("test_paths_note")]
        note = "\n".join(filter(None, notes)) or None
        verdict: RunVerdict = result["verdict"]
        report: PytestReport | None = result.get("test_results")
        finished: FinishedRun | None = None
        if coverage_run is not None:
            # Without a parsed report, JSON from import-time lines proves nothing.
            data = (
                read_coverage_report(coverage_run.temp_dir)
                if report is not None
                else None
            )
            finished = finish_coverage_run(coverage_run, data, report, verdict)

        action_result = pytest_action_result(result, context)
        # Only "ok"/"findings" carry the digest; skipped/error never did.
        if (
            finished is not None
            and finished.data is not None
            and action_result.status in ("ok", "findings")
        ):
            digest = format_coverage_digest(
                finished.data,
                finished.selection,
                fail_under=fail_under,
                **finished.outcome,
            )
            action_result.raw = "\n".join([digest, *finished.notes])
        if action_result.status in ("error", "skipped"):
            # One line: the headline first, then the notes.
            parts = [action_result.summary, *notes]
            action_result.summary = "; ".join(_one_line(p) for p in parts if p)
            return action_result
        return _with_note(action_result, note)
    finally:
        if temp_dir is not None and not context.keep_temp_files:
            shutil.rmtree(temp_dir, ignore_errors=True)


def _run_format(context: ToolContext, depth: str) -> ActionResult:
    """Run the formatter at `depth` and map the outcome onto an ActionResult.

    Returns:
        "error" if the formatter cannot be resolved, a formatter tool is
        unavailable, target directories cannot be resolved, or a step
        failed outside check mode; "findings" with one Finding per path
        that would be reformatted in check mode; else "ok".
    """
    check_only = depth == "check"
    project_dir = context.project_dir

    try:
        steps = resolve_steps(project_dir)
        validate_steps(steps)
    except ValueError as exc:
        return ActionResult(status="error", summary=str(exc))

    for step in steps:
        tool = step_tool(step)
        if not context.is_tool_available(tool):
            return ActionResult(
                status="error", summary=context.unavailable_message(tool)
            )

    dirs = resolve_target_directories(str(project_dir), None, "formatter")
    if isinstance(dirs, str):
        return ActionResult(status="error", summary=dirs)

    timeouts = {step: context.resolve_timeout(step_tool(step)) for step in steps}
    results = run_format_code(
        str(context.environment.interpreter),
        project_dir,
        dirs,
        steps,
        check_only,
        timeouts=timeouts,
        environment=context.tool_environment,
    )
    raw = "\n\n".join(result.output for result in results.values())

    broken = [
        step
        for step, result in results.items()
        if result.unparsable_files or (not result.success and not check_only)
    ]
    if broken:
        action_result = ActionResult(
            status="error",
            summary=f"Formatting failed in step(s): {', '.join(broken)}",
        )
        action_result.raw = raw
        return action_result

    changed = sorted(
        {path for result in results.values() for path in result.files_changed}
    )
    findings = (
        [
            Finding(
                key=f"format|check|{path}",
                message=f"{path} needs reformatting",
                path=path,
            )
            for path in changed
        ]
        if check_only
        else []
    )
    action_result = _result_from_findings(
        error=None,
        findings=findings,
        ok_summary="Formatting is up to date.",
        findings_summary=f"{len(changed)} file(s) need reformatting.",
    )
    action_result.raw = raw
    return action_result


class PythonToolkit(Toolkit):
    """mcp-coder's Python toolkit: runs mcp-tools-py's checkers directly."""

    def describe(self) -> ToolkitInfo:
        """Describe PythonToolkit's actions, depths and LLM permissions.

        `run` only handles `test` so far; `format`/`check` are declared here
        regardless, since this is static data, not tied to `run`'s current
        completeness.

        Returns:
            The final ToolkitInfo for all three actions.
        """
        return ToolkitInfo(
            actions={
                "format": ["apply", "check"],
                "check": ["quick", "standard", "full"],
                "test": ["quick", "standard", "unattended", "full"],
            },
            params_schema={
                "type": "object",
                "properties": {},
                "additionalProperties": False,
            },
            llm_permissions={
                "format": {
                    depth: ["mcp__mcp-tools-py__run_format_code"]
                    for depth in ("apply", "check")
                },
                "check": {
                    depth: [
                        f"mcp__mcp-tools-py__run_{tool.replace('-', '_')}_check"
                        for tool in tools
                    ]
                    for depth, tools in _CHECK_DEPTHS.items()
                },
                "test": {
                    depth: ["mcp__mcp-tools-py__run_pytest_check"]
                    for depth in ("quick", "standard", "unattended", "full")
                },
            },
        )

    def run(self, request: ActionRequest) -> ActionResult:
        """Run one action at one depth.

        Returns:
            The action outcome; status "error" for an action or depth that
            `describe` doesn't declare, or when VIRTUAL_ENV is set but has no
            interpreter.
        """
        actions = self.describe().actions
        depths = actions.get(request.action)
        if depths is None:
            return ActionResult(
                status="error",
                summary=f"Unknown action '{request.action}'; "
                f"declared: {', '.join(actions)}.",
            )
        if request.depth not in depths:
            return ActionResult(
                status="error",
                summary=f"Unknown depth '{request.depth}' for action "
                f"'{request.action}'; declared: {', '.join(depths)}.",
            )
        try:
            context = _build_context(request.project_dir)
        except FileNotFoundError as exc:
            return ActionResult(status="error", summary=str(exc))
        if request.action == "test":
            excluded = resolve_excluded_markers(
                self.config, UNATTENDED_EXCLUDED_MARKERS
            )
            return _run_test(context, request.depth, excluded)
        if request.action == "format":
            return _run_format(context, request.depth)
        return _run_check(context, request.depth)

    def verify(self, project_dir: Path, action: str | None = None) -> list[VerifyItem]:
        """Check that the tools `action` drives are available.

        - None: every tool, pylint_workers, pytest-json-report, pytest-cov,
          pytest_workers, plus "formatter".
        - "format": "formatter" plus the tools of the resolved formatter
          steps (none when no formatter resolves).
        - "check": the tools of the `full` check depth, plus pylint_workers.
        - "test": pytest, pytest-json-report, pytest-cov, pytest_workers,
          plus one "warning" item per empty `test@unattended` integration
          group, and an `external-markers` "warning" naming configured
          markers the project does not register (see `_marker_group_items`).

        For None and "test", an invalid `external-markers` config value adds
        one "error" item named `external-markers`, and "test" then reports
        no marker groups.

        Returns:
            One VerifyItem per tool, plus one named "formatter" for whether a
            formatter can be resolved for `project_dir`; a single "error"
            item named after `action` when `describe` doesn't declare it; a
            single "error" item named "environment" when VIRTUAL_ENV is set
            but has no interpreter.
        """
        actions = self.describe().actions
        if action is not None and action not in actions:
            return [
                VerifyItem(
                    name=action,
                    status="error",
                    message=f"Unknown action '{action}'; "
                    f"declared: {', '.join(actions)}.",
                )
            ]
        try:
            context = _build_context(project_dir)
        except FileNotFoundError as exc:
            return [VerifyItem(name="environment", status="error", message=str(exc))]
        per_action = {"test": ["pytest"], "check": list(_CHECK_DEPTHS["full"])}
        tools = per_action.get(action or "", sorted(TOOL_MODULES))
        formatter_items: list[VerifyItem] = []
        if action in (None, "format"):
            try:
                steps = resolve_steps(project_dir)
                formatter_items.append(VerifyItem(name="formatter", status="ok"))
                if action == "format":
                    tools = sorted({step_tool(step) for step in steps})
            except ValueError as exc:
                formatter_items.append(
                    VerifyItem(name="formatter", status="error", message=str(exc))
                )
                if action == "format":
                    tools = []
        distribution_items = (
            [
                *_distribution_items(context),
                VerifyItem("pytest_workers", *workers_verify("pytest_workers")),
            ]
            if action in (None, "test")
            else []
        )
        workers_items = (
            [VerifyItem("pylint_workers", *workers_verify("pylint_workers"))]
            if action in (None, "check")
            else []
        )
        excluded = resolve_excluded_markers(self.config, UNATTENDED_EXCLUDED_MARKERS)
        config_items = (
            [VerifyItem(EXTERNAL_MARKERS_KEY, "error", excluded)]
            if isinstance(excluded, str) and action in (None, "test")
            else []
        )
        marker_items = (
            _marker_group_items(context, excluded, EXTERNAL_MARKERS_KEY in self.config)
            if action == "test" and not isinstance(excluded, str)
            else []
        )
        return (
            [_tool_item(context, tool) for tool in tools]
            + workers_items
            + distribution_items
            + formatter_items
            + config_items
            + marker_items
        )

    def prompt_fragments(self) -> dict[str, str]:
        """Prompt text PythonToolkit contributes to mcp-coder's prompts.

        Returns:
            `language_context`, `check_instructions`,
            `check_instructions.unattended` — the pytest marker filter of the
            `unattended` test depth — `fix.check` — fix the findings of any
            checker — and `fix.test` — fix the failing tests and re-run only
            those. Neither fix prompt has a placeholder: the actual output
            travels via `ActionResult.fix_text`. The unattended filter
            follows the config's `external-markers`, and is "" when that
            value is invalid.
        """
        excluded = resolve_excluded_markers(self.config, UNATTENDED_EXCLUDED_MARKERS)
        return {
            "language_context": "This is a Python project.",
            "check_instructions": (
                "After each change, run `run_mypy_check`, `run_ruff_check` and "
                "`run_pytest_check`. While working, test only the changed modules: "
                "pass their test files as relative paths in `extra_args` (an absolute "
                "path is ignored and the whole suite runs). Run the full unit suite "
                "once before you finish, as the project's rules define it; if it "
                "fails, fix and re-run only the failed tests and the changed modules' "
                "tests. Run `run_pylint_check` only when CI reports a pylint "
                "finding, or when the issue or the user asks for it; a check list in "
                "a plan step or tracker sub-task does not count as asking."
            ),
            "check_instructions.unattended": unattended_instructions(
                excluded, _STRICT_MARKERS_OFF
            ),
            "fix.check": _FIX_CHECK_PROMPT,
            "fix.test": _FIX_TEST_PROMPT,
        }
