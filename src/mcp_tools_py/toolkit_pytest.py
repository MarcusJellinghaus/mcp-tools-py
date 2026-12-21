"""The pytest side of PythonToolkit's `test` action.

Maps a `check_code_with_pytest` result onto an `ActionResult`, resolves the
markers `test@unattended` excludes from the toolkit config, and runs its
marker groups. Sits below `mcp_tools_py.toolkit` and never imports it.
"""

import json
import keyword
import logging
import os
import tempfile
import time
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

from mcp_coder_utils.toolkit import ActionResult, Finding, VerifyItem

from mcp_tools_py.code_checker_pytest.models import PytestReport, Test
from mcp_tools_py.code_checker_pytest.reporting import (
    XDIST_MARKER,
    collectors_failed_line,
    selected_count,
)
from mcp_tools_py.code_checker_pytest.runners import check_code_with_pytest
from mcp_tools_py.code_checker_pytest.utils import get_pytest_exit_code_info
from mcp_tools_py.code_checker_pytest.verdict import (
    XDIST_HINT,
    RunStatus,
    RunVerdict,
    cap_problems,
    format_error_text,
    format_suspicious_text,
)
from mcp_tools_py.toolkit_checks import _result_from_findings
from mcp_tools_py.toolkit_summaries import (
    _last_line,
    _named,
    _one_line,
    timeout_text,
)
from mcp_tools_py.utils.project_config import (
    read_pyproject_tool_tables,
    resolve_test_paths,
)
from mcp_tools_py.utils.pytest_config_file import locate_pytest_config
from mcp_tools_py.utils.subprocess_runner import execute_command
from mcp_tools_py.utils.tool_context import ToolContext

logger = logging.getLogger(__name__)

_FAILED_OUTCOMES = ("failed", "error")
_XDIST_KEY = "pytest|collection|xdist"
# pytest: "Interrupted: N error(s) during collection"
_COLLECTION_INTERRUPTED = "during collection"
# Run by path: mcp_tools_py isn't installed in the target environment.
_COLLECT_SCRIPT = (
    Path(__file__).parent / "utils" / "target_scripts" / "collect_markers.py"
)
_MARKS_FAILED = "could not collect the tests' markers"
EXTERNAL_MARKERS_KEY = "external-markers"
PYTEST_CONFIG_ITEM = "pytest config"
_PYTEST_COV_NOTE = (
    "pytest-cov is not installed in the project environment; "
    "only the `full` test depth needs it."
)


def pytest_verify_items(context: ToolContext) -> list[VerifyItem]:
    """Report the pytest plugins the test action needs, and the pytest config.

    Returns:
        A "pytest-json-report" item ("ok" or "error" with the standard
        message) and a "pytest-cov" item ("ok" or "warning"); both are "ok"
        when the environment probe fails. Plus one "error" item named
        `PYTEST_CONFIG_ITEM` when mcp-tools-py can't read the project's
        pytest config: an INI file wins, pyproject.toml has both pytest
        tables, or a config file is invalid or unreadable.
    """
    json_ok = context.is_distribution_available("pytest-json-report")
    cov_ok = context.is_distribution_available("pytest-cov")
    items = [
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
    root = context.project_dir
    try:
        # Lazy: pyproject.toml is parsed only when no dedicated file wins.
        config = locate_pytest_config(root, lambda: read_pyproject_tool_tables(root))
    except (ValueError, OSError) as exc:
        return [*items, VerifyItem(PYTEST_CONFIG_ITEM, "error", str(exc))]
    if config.problem:
        items.append(VerifyItem(PYTEST_CONFIG_ITEM, "error", config.problem))
    return items


def _test_failure_summary(test: Test) -> str:
    """One-line failure summary for a failing or erroring pytest Finding.

    Returns:
        The call stage's crash message, falling back to the setup stage's,
        falling back to the bare outcome.
    """
    if test.call and test.call.crash:
        return test.call.crash.message
    if test.setup and test.setup.crash:
        return test.setup.crash.message
    return test.outcome


def _collector_findings(report: PytestReport) -> list[Finding]:
    """One Finding per failed collector; xdist mismatches collapse into one.

    Returns:
        A Finding per distinct failed collector node id, keyed by it, whose
        message is the last non-empty `longrepr` line; then, if any collector
        failed with an xdist collection mismatch, one `_XDIST_KEY` Finding
        without a path carrying `XDIST_HINT`.
    """
    by_id: dict[str, Finding] = {}
    xdist: Finding | None = None
    for collector in report.collectors or []:
        if collector.outcome not in _FAILED_OUTCOMES:
            continue
        text = collector.longrepr or ""
        if XDIST_MARKER in text:
            xdist = xdist or Finding(
                key=_XDIST_KEY, message=f"{XDIST_MARKER}\n{XDIST_HINT}"
            )
        elif collector.nodeid not in by_id:
            lines = [line.strip() for line in text.splitlines() if line.strip()]
            by_id[collector.nodeid] = Finding(
                key=collector.nodeid,
                message=lines[-1] if lines else "collection failed",
                path=collector.nodeid.split("::")[0],
            )
    return [*by_id.values(), *([xdist] if xdist else [])]


def _is_collection_error(report: PytestReport, verdict: RunVerdict) -> bool:
    """True when an ERROR verdict was caused by collection errors.

    Exit code 1 (tests failed) without any failed/errored test means only
    collectors failed. Exit code 2 is also pytest's KeyboardInterrupt code,
    so it additionally needs pytest's "during collection" line.

    Returns:
        Whether `verdict` is an ERROR that collection errors explain.
    """
    if verdict.status is not RunStatus.ERROR:
        return False
    if verdict.exit_code == 1:
        return True
    output = report.error_context.error_message if report.error_context else ""
    return verdict.exit_code == 2 and _COLLECTION_INTERRUPTED in output


def _headline(label: str, head: str, detail: str = "") -> str:
    """One summary line: `head` named by `label`, then the detail.

    Returns:
        `_named(label, head)`, plus ` - <detail>` when `detail` is set.
    """
    line = _named(label, head)
    return f"{line} - {detail}" if detail else line


def _error_action(
    result: dict[str, Any],
    report: PytestReport | None,
    verdict: RunVerdict,
    context: ToolContext,
    label: str,
) -> ActionResult:
    """The "error" or "skipped" result of a run whose verdict isn't mapped.

    Returns:
        "skipped" for no tests found, else "error"; the summary is one line
        naming `label` (the timeout and its source on a timeout), `raw`
        holds the problems or `format_error_text`.
    """
    problems = verdict.problems
    first = problems[0] if problems else ""
    error_message: str = result.get("error_message") or first
    if result.get("timed_out"):
        headline = f"{label} {timeout_text(context, 'pytest')}"
    elif any("No Tests Found" in p for p in problems):
        return ActionResult(
            status="skipped",
            summary=_headline(label, error_message),
            raw="\n".join(problems),
        )
    elif report is None:
        stderr: str = result.get("stderr") or ""
        headline = _headline(label, error_message, _last_line(stderr))
    else:
        code = verdict.exit_code
        meaning = get_pytest_exit_code_info(code)[0]
        headline = _headline(
            label, f"exit code {code} ({meaning})", _last_line(*reversed(problems))
        )
    return ActionResult(
        status="error", summary=headline, raw=format_error_text(report, verdict)
    )


def pytest_action_result(
    result: dict[str, Any], context: ToolContext, label: str = "pytest"
) -> ActionResult:
    """Map a `check_code_with_pytest` result onto an ActionResult (no notes).

    Failed collectors become findings too, also when collection errors
    alone made the verdict ERROR (exit 1, or exit 2 "during collection").

    Args:
        result: The `check_code_with_pytest` result.
        context: The context of the run, used to name a timeout's source.
        label: Names the run in `error` and `skipped` summaries.

    Returns:
        "error" if the verdict is ERROR (other than "no tests found" or one
        caused by failed collectors), or FAILED without any failing/erroring
        test or collector; "skipped" for no tests found; "findings" with one
        Finding per failing/erroring test and per failed collector (one for
        all xdist mismatches); "ok" for PASSED, and for SUSPICIOUS with a
        "Not verified" summary. `error` and `skipped` summaries are one line
        led by `label`, with the details in `raw`.
    """
    verdict: RunVerdict = result["verdict"]
    report: PytestReport | None = result.get("test_results")

    # Before the `known` gate: a real collection failure arrives as ERROR.
    collector_findings = _collector_findings(report) if report else []
    collection_error = report is not None and _is_collection_error(report, verdict)
    known = (RunStatus.PASSED, RunStatus.FAILED, RunStatus.SUSPICIOUS)
    if report is None or (
        verdict.status not in known and not (collection_error and collector_findings)
    ):
        return _error_action(result, report, verdict, context, label)

    summary_text: str = result["summary_text"]
    findings = [
        *(
            Finding(
                key=test.nodeid,
                message=_test_failure_summary(test),
                path=test.nodeid.split("::")[0],
            )
            for test in report.tests or []
            if test.outcome in _FAILED_OUTCOMES
        ),
        *collector_findings,
    ]
    count_line = collectors_failed_line(report)
    count_text = f"{count_line}\n\n" if count_line else ""
    failed_summary = f"{summary_text}\n\n{count_text}{cap_problems(verdict.problems)}"
    if verdict.status is RunStatus.FAILED and not findings:
        head = f"{summary_text} {count_line}" if count_line else summary_text
        return ActionResult(
            status="error",
            summary=_headline(label, head, _last_line(*reversed(verdict.problems))),
            raw=failed_summary,
        )
    ok_summary = (
        format_suspicious_text(report.summary.collected, report.summary.deselected)
        if verdict.status is RunStatus.SUSPICIOUS
        else summary_text
    )
    return _result_from_findings(
        error=None,
        findings=findings,
        ok_summary=ok_summary,
        findings_summary=failed_summary if count_line else summary_text,
        # Node ids for tests and collectors; the xdist finding has no path.
        locations=[f.key if f.path else None for f in findings],
    )


def resolve_excluded_markers(
    config: Mapping[str, Any], default: list[str]
) -> list[str] | str:
    """The `test@unattended` exclusion filter entries, from the toolkit config.

    The key's value overrides `default`, it does not extend it. Each entry
    must be a plain marker name (an identifier, not a Python keyword), as the
    entries are joined into a pytest `-m` expression.

    Args:
        config: The toolkit's own config section.
        default: Filter entries of the form "not <name>", used when the key
            is unset.

    Returns:
        A copy of `default` when the key is unset; `["not <name>", ...]` for a
        valid value (`[]` excludes nothing); otherwise one error message naming
        `[tool.mcp-coder.toolkit.mcp-tools-py] external-markers`.
    """
    if EXTERNAL_MARKERS_KEY not in config:
        return list(default)
    value = config[EXTERNAL_MARKERS_KEY]
    if not isinstance(value, list) or not all(
        isinstance(e, str) and e.isidentifier() and not keyword.iskeyword(e)
        for e in value
    ):
        return (
            f"[tool.mcp-coder.toolkit.mcp-tools-py] {EXTERNAL_MARKERS_KEY}:"
            f" {value!r} is not a list of plain marker names"
        )
    return [f"not {name}" for name in value]


def unattended_instructions(excluded: list[str] | str, extra_args: list[str]) -> str:
    """The `check_instructions.unattended` prompt fragment.

    Args:
        excluded: `resolve_excluded_markers` output.
        extra_args: The pytest arguments that turn `--strict-markers` off.

    Returns:
        "" for an invalid config (an error string); a no-filter sentence for
        `[]`; otherwise the markers/extra_args instruction.
    """
    if isinstance(excluded, str):
        return ""
    if not excluded:
        return (
            "When you run `mcp__mcp-tools-py__run_pytest_check`, pass no "
            "`markers` filter: this project's unattended runs deselect no tests."
        )
    names = ", ".join(m.removeprefix("not ") for m in excluded)
    return (
        "When you run `mcp__mcp-tools-py__run_pytest_check`, pass "
        f"markers={json.dumps(excluded)} and "
        f"extra_args={json.dumps(extra_args)}. This deselects "
        f"tests marked {names}; the -o option stops projects using "
        "--strict-markers from rejecting marker names they do not "
        "register."
    )


def unregistered_items(excluded: list[str], registered: list[str]) -> list[VerifyItem]:
    """The `verify` warning for filter entries the project does not register.

    Args:
        excluded: Filter entries of the form "not <name>".
        registered: The project's registered marker names.

    Returns:
        One "warning" item named `external-markers` listing the unregistered
        names, or `[]` when every name is registered.
    """
    bare = [entry.removeprefix("not ") for entry in excluded]
    unregistered = [name for name in bare if name not in registered]
    if not unregistered:
        return []
    return [
        VerifyItem(
            name=EXTERNAL_MARKERS_KEY,
            status="warning",
            message=f"not registered pytest markers: {', '.join(unregistered)}"
            " - check for a typo",
        )
    ]


def unattended_groups(
    registered: list[str], excluded: list[str]
) -> list[tuple[str, list[str]]]:
    """The pytest groups of `test@unattended`, in run order.

    The unit group comes first and is always present: it excludes every
    registered `*integration` marker and keeps every `excluded` entry, also
    those the project doesn't register. Then one group per registered
    `*integration` marker not in `excluded`, in `registered` order; each also
    excludes every earlier marker group, so a test with two markers runs once.

    Args:
        registered: Registered marker names; duplicates are ignored.
        excluded: Filter entries of the form "not <name>".

    Returns:
        `(group_name, markers)` pairs; `markers` is passed as `markers=` to
        `check_code_with_pytest`.
    """
    excluded_names = {m.removeprefix("not ") for m in excluded}
    names = [
        n
        for n in dict.fromkeys(registered)
        if n.endswith("integration") and n not in excluded_names
    ]
    groups = [("unit", [*(f"not {n}" for n in names), *excluded])]
    for i, name in enumerate(names):
        groups.append((name, [name, *excluded, *(f"not {n}" for n in names[:i])]))
    return groups


def _quoted(names: list[str]) -> str:
    """Quote and join names for a WARNING text.

    Returns:
        Each name in double quotes, joined by ", ".
    """
    return ", ".join(f'"{n}"' for n in names)


def _count_phrase(count: int, singular: str, plural: str) -> str:
    """Pair a count with the matching noun form.

    Returns:
        "<count> <singular>" when count is 1, else "<count> <plural>".
    """
    return f"{count} {singular if count == 1 else plural}"


def diagnose_group(
    name: str,
    earlier: list[str],
    excluded: list[str],
    marks: dict[str, list[str]],
) -> str | None:
    """Why the `test@unattended` group of marker `name` selects no tests.

    A test carrying `name` is dropped from the group when it also carries an
    excluded marker (this wins) or the marker of an earlier group, which
    already ran it.

    Args:
        name: The group's marker.
        earlier: The integration group markers that run before it, in run order.
        excluded: Filter entries of the form "not <name>", the effective list
            from `resolve_excluded_markers`.
        marks: Marker names per collected test node id.

    Returns:
        The WARNING text, or None when the group selects at least one test.
    """
    carriers = [m for m in marks.values() if name in m]
    if not carriers:
        return (
            f'pytest marker "{name}": registered, but no test uses it'
            " - remove it from the markers list"
        )
    excluded_names = [e.removeprefix("not ") for e in excluded]
    n_excluded = n_ran = 0
    hit_excluded: set[str] = set()
    hit_groups: set[str] = set()
    for carrier in carriers:
        hits = [e for e in excluded_names if e in carrier]
        prior = [g for g in earlier if g in carrier]
        if hits:
            n_excluded += 1
            hit_excluded.update(hits)
        elif prior:
            n_ran += 1
            hit_groups.add(prior[0])
        else:
            return None
    names = _quoted([e for e in excluded_names if e in hit_excluded])
    groups = [g for g in earlier if g in hit_groups]
    group_word = "group" if len(groups) == 1 else "groups"
    head = f'pytest marker "{name}": no tests selected - '
    carry = "carries" if n_excluded == 1 else "carry"
    if not n_ran:
        return (
            f"{head}its {_count_phrase(n_excluded, 'test', 'tests')} also {carry}"
            f" {names} (excluded). Remove the marker or the second tag"
        )
    ran = f"already {'runs' if n_ran == 1 else 'run'} in {group_word} {_quoted(groups)}"
    if not n_excluded:
        return f"{head}its {_count_phrase(n_ran, 'test', 'tests')} {ran}"
    return (
        f"{head}of its {len(carriers)} tests, {n_excluded} also {carry}"
        f" {names} (excluded), {n_ran} {ran}"
    )


def collect_marks(
    context: ToolContext, names: list[str], extra_args: list[str]
) -> dict[str, list[str]] | str:
    """Marker names per collected test carrying any of `names`, by one collection.

    Runs `collect_markers.py` under the project interpreter with the real
    group run's rootdir, test paths, venv bin on PATH and `extra_args`. The
    explicit `-m` overrides any `-m` in the project's `addopts`, as the group
    run's does.

    Args:
        context: The project and its Python environment.
        names: Marker names; a test carrying any of them is collected.
        extra_args: Extra pytest arguments of the real run.

    Returns:
        {nodeid: marker names}, or a one-line message starting with
        `_MARKS_FAILED` on timeout, run failure, an exit code other than 0/5,
        or an unreadable output file.
    """
    project_dir = str(context.project_dir)
    try:
        paths = resolve_test_paths(project_dir, context.test_folder)[0]
    except (ValueError, OSError) as exc:
        return f"{_MARKS_FAILED}: {exc}"
    timeout_seconds = context.resolve_timeout("pytest")
    venv_bin = str(context.environment.bin_dir)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as workdir:
        out_file = os.path.join(workdir, "marks.json")
        result = execute_command(
            [
                str(context.environment.interpreter),
                str(_COLLECT_SCRIPT),
                out_file,
                "-m",
                " or ".join(names),
                "--rootdir",
                project_dir,
                *(os.path.join(project_dir, path) for path in paths),
                *extra_args,
            ],
            cwd=project_dir,
            timeout_seconds=timeout_seconds,
            env={"PATH": f"{venv_bin}{os.pathsep}{os.environ.get('PATH', '')}"},
        )
        if result.timed_out:
            return f"{_MARKS_FAILED}: {timeout_text(context, 'pytest')}"
        if result.execution_error:
            return f"{_MARKS_FAILED}: {result.execution_error}"
        if result.return_code not in (0, 5):
            tail = _last_line(result.stderr or "", result.stdout or "")
            cause = f"exit code {result.return_code}"
            return f"{_MARKS_FAILED}: {cause}{f' - {tail}' if tail else ''}"
        try:
            with open(out_file, encoding="utf-8") as handle:
                marks: dict[str, list[str]] = json.load(handle)
        except (OSError, ValueError):
            return f"{_MARKS_FAILED}: no marker data"
    return marks


def _group_line(name: str, result: dict[str, Any], status: str, elapsed: float) -> str:
    """One summary/log line for a finished group.

    The outcome comes from the verdict, so a timeout reads "timed out" and a
    SUSPICIOUS run "ok (not verified)"; the failed-collector count is kept.

    Returns:
        "<name>: <N> tests, <outcome>[, <collectors>], <seconds> s[, <workers>]";
        the test count is left out when the group has no report and was not
        skipped.
    """
    report: PytestReport | None = result.get("test_results")
    verdict: RunVerdict = result["verdict"]
    if report is not None:
        tests: int | None = selected_count(report.summary)
    else:
        tests = 0 if status == "skipped" else None
    if result.get("timed_out"):
        outcome = "timed out"
    elif verdict.status is RunStatus.SUSPICIOUS:
        outcome = f"{status} (not verified)"
    else:
        outcome = status
    collectors = collectors_failed_line(report) if report else ""
    parts = [
        f"{tests} tests" if tests is not None else None,
        outcome,
        collectors or None,
        f"{elapsed:.1f} s",
        result.get("workers_note"),
    ]
    return f"{name}: " + ", ".join(p for p in parts if p)


def _empty_group_messages(
    context: ToolContext,
    groups: list[tuple[str, list[str]]],
    empty: list[int],
    extra_args: list[str],
    excluded: list[str],
) -> list[str]:
    """The WARNING text for each empty integration group, by one collection.

    Args:
        context: The project and its Python environment.
        groups: The run's groups, unit group first.
        empty: Indexes into `groups` of the empty integration groups.
        extra_args: Extra pytest arguments of the real run.
        excluded: Filter entries of the form "not <name>".

    Returns:
        One message per entry of `empty`, in order: `diagnose_group`'s
        reason, or a "reason unknown" text when the collection failed or
        finds a selected test.
    """
    names = [name for name, _ in groups[1:]]
    marks = collect_marks(context, names, extra_args)
    messages = []
    for i in empty:
        name = groups[i][0]
        if isinstance(marks, str):
            reason, cause = None, marks
        else:
            earlier = names[: names.index(name)]
            reason = diagnose_group(name, earlier, excluded, marks)
            cause = "the diagnostic collection selects tests"
        messages.append(
            reason
            or f'pytest marker "{name}": no tests selected (reason unknown: {cause})'
        )
    return messages


def run_unattended(
    context: ToolContext,
    groups: list[tuple[str, list[str]]],
    extra_args: list[str],
    excluded: list[str],
) -> ActionResult:
    """Run each group as its own pytest invocation and merge the outcomes.

    Every group gets the full resolved pytest timeout of `context`. An
    `error` group (including a timeout) stops the run; later groups are
    listed as "Not run". Findings are unioned, de-duplicated by key (first
    wins). Logs the plan, then each group's line as it finishes (INFO).

    An empty (skipped) integration group then gets one WARNING naming the
    reason, also appended to its summary line; all empty groups share one
    diagnostic collection. An empty `unit` group gets no WARNING.

    Args:
        context: The project and its Python environment.
        groups: `unattended_groups` output, unit group first.
        extra_args: Extra pytest arguments for every group run.
        excluded: Filter entries of the form "not <name>", used to diagnose
            empty groups.

    Returns:
        "skipped" when every group was skipped; otherwise "error" > "findings"
        > "ok". An "ok" or "findings" summary holds the test-paths note once,
        then one line per group. An "error" or "skipped" summary is one line,
        joined with "; ": the failed group's headline (labelled
        `pytest (group <name>)`) or "pytest: no tests selected in any group",
        the test-paths note, each finished group's line and "Not run: ...".
        An "error" result keeps the earlier groups' findings and `fix_text`;
        its `raw` holds the failed group's details.
    """
    logger.info(
        "test@unattended: %d pytest groups: %s",
        len(groups),
        ", ".join(name for name, _ in groups),
    )
    lines: list[str] = []
    statuses: list[str] = []
    findings: dict[str, Finding] = {}
    paths_note: str | None = None
    failure: str | None = None
    failure_raw = ""
    not_run: list[str] = []
    for i, (name, markers) in enumerate(groups):
        start = time.monotonic()
        result = check_code_with_pytest(
            str(context.project_dir),
            python_executable=str(context.environment.interpreter),
            test_folder=context.test_folder,
            markers=markers,
            extra_args=list(extra_args),
            venv_bin=str(context.environment.bin_dir),
            keep_temp_files=context.keep_temp_files,
            timeout_seconds=context.resolve_timeout("pytest"),
        )
        elapsed = time.monotonic() - start
        action = pytest_action_result(result, context, label=f"pytest (group {name})")
        paths_note = paths_note or result.get("test_paths_note")
        line = _group_line(name, result, action.status, elapsed)
        logger.info(line)
        statuses.append(action.status)
        for finding in action.findings:
            findings.setdefault(finding.key, finding)
        if action.status == "error":
            # The headline names the group; its line would repeat it.
            failure, failure_raw = action.summary, action.raw
            not_run = [later for later, _ in groups[i + 1 :]]
            break
        lines.append(line)

    empty = [
        i
        for i, status in enumerate(statuses)
        if status == "skipped" and groups[i][0] != "unit"
    ]
    if empty:
        messages = _empty_group_messages(context, groups, empty, extra_args, excluded)
        for i, message in zip(empty, messages, strict=True):
            logger.warning(message)
            lines[i] += f" - {message}"
    not_run_line = f"Not run: {', '.join(not_run)}" if not_run else None
    all_skipped = all(status == "skipped" for status in statuses)
    head = failure or (
        "pytest: no tests selected in any group" if all_skipped else None
    )
    if head:
        parts = [head, paths_note, *lines, not_run_line]
        summary = "; ".join(_one_line(p) for p in parts if p)
    else:
        summary = "\n\n".join(filter(None, [paths_note, "\n".join(lines)]))
    if all_skipped:
        return ActionResult(status="skipped", summary=summary)
    merged = list(findings.values())
    # Built without `error` so fix_text renders the earlier groups' findings.
    merged_result = _result_from_findings(
        error=None,
        findings=merged,
        ok_summary=summary,
        findings_summary=summary,
        locations=[f.key if f.path else None for f in merged],
    )
    if failure is not None:
        return replace(merged_result, status="error", raw=failure_raw)
    return merged_result
