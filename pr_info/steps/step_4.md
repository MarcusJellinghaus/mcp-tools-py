# Step 4 — `run_unattended` and wiring into `_run_test`

## LLM prompt

Read `pr_info/steps/summary.md` for context, then implement this step
(`pr_info/steps/step_4.md`) only. Steps 1–3 are done: `check_code_with_pytest` returns
`timed_out`, `toolkit_pytest.py` holds `pytest_action_result` and `unattended_groups`.
Write the tests first, then the code. Run `run_pylint_check`,
`run_pytest_check(markers=["not integration"])`, `run_mypy_check`,
`run_lint_imports_check` and `check_file_size`; all must pass. Run `run_format_code`,
then commit with one commit for this step.

## WHERE

- `src/mcp_tools_py/toolkit_pytest.py` — `run_unattended`, `_group_line`, module logger
- `src/mcp_tools_py/toolkit.py` — `_run_test`
- `tests/test_toolkit_unattended.py` — new classes
- `tests/test_toolkit_test.py` — adjust the existing unattended tests
- `docs/pyproject-configuration.md`, `docs/upgrade-notes.md`

## WHAT

```python
logger = logging.getLogger(__name__)

def run_unattended(
    context: ToolContext, groups: list[tuple[str, list[str]]], extra_args: list[str]
) -> ActionResult:
    """Run each group as its own pytest invocation and merge the outcomes."""

def _group_line(
    name: str, result: dict[str, Any], status: str, elapsed: float
) -> str:
    """One summary/log line for a finished group."""
```

## HOW

`toolkit_pytest.py` additionally imports `logging`, `time`, `check_code_with_pytest`,
`selected_count` (from `code_checker_pytest.reporting`) and `ToolContext`.

Each group calls `check_code_with_pytest` with the same keyword arguments `_run_test`
uses today: `str(context.project_dir)`, `python_executable=str(context.environment.interpreter)`,
`test_folder=context.test_folder`, `markers=markers`, `extra_args=list(extra_args)`,
`venv_bin=str(context.environment.bin_dir)`, `keep_temp_files=context.keep_temp_files`,
`timeout_seconds=context.resolve_timeout("pytest")`. The caller passes a context that
already carries `_LONG_TEST_TIMEOUT`, so every group gets the full timeout.

In `toolkit.py` `_run_test`, right after
`if depth != "quick": context = replace(context, check_timeout=_LONG_TEST_TIMEOUT)`:

```python
if depth == "unattended":
    names = _registered_markers(context)
    if isinstance(names, str):
        return ActionResult(status="error", summary=names)
    groups = unattended_groups(names, UNATTENDED_EXCLUDED_MARKERS)
    return run_unattended(context, groups, _STRICT_MARKERS_OFF)
```

Then remove the now-dead unattended branches below it (`markers = list(UNATTENDED_…) if
depth == "unattended" else None` → `markers = None`; `extra_args = list(_STRICT_MARKERS_OFF)
if depth == "unattended" else []` → `extra_args: list[str] = []`) and update the
`_run_test` docstring (unattended runs one invocation per group, see `run_unattended`;
marker read failure is `error` for `quick` and `unattended`).

## ALGORITHM (`run_unattended`)

```
logger.info("test@unattended: %d pytest groups: %s", len(groups), names joined)
for i, (name, markers) in enumerate(groups):
    start = time.monotonic(); result = check_code_with_pytest(...); elapsed = monotonic() - start
    action = pytest_action_result(result); paths_note = paths_note or result.get("test_paths_note")
    line = _group_line(name, result, action.status, elapsed); lines.append(line); logger.info(line)
    statuses.append(action.status); findings.update({f.key: f for f in action.findings if f.key not in findings})
    if action.status == "error": failure = action.summary; not_run = names of groups[i+1:]; break
```

Then:

```
if not_run: lines.append(f"Not run: {', '.join(not_run)}")
summary = "\n\n".join(filter(None, [paths_note, "\n".join(lines), failure]))
if all(s == "skipped" for s in statuses): return ActionResult(status="skipped", summary=summary)
merged = list(findings.values())   # dict keyed by Finding.key, insertion order = first occurrence
return _result_from_findings(error=summary if failure is not None else None,
    findings=merged, ok_summary=summary, findings_summary=summary,
    locations=[f.key if f.path else None for f in merged])
```

`_result_from_findings` yields `error` > `findings` > `ok`, which is the required
worst-status-wins order once the all-skipped case is handled.

`_group_line` — the outcome comes from the group's verdict, not `status` alone, so the
signals today's single-run summary carries (`format_suspicious_text`'s "Not verified",
the `collectors_failed_line` count) survive in the merged summary:

```
report = result.get("test_results")
verdict = result["verdict"]
tests = selected_count(report.summary) if report else (0 if status == "skipped" else None)
if result.get("timed_out"):
    outcome = "timed out"
elif verdict.status is RunStatus.SUSPICIOUS:
    outcome = f"{status} (not verified)"          # "ok (not verified)"
else:
    outcome = status
collectors = collectors_failed_line(report) if report else ""
parts = [f"{tests} tests" if tests is not None else None, outcome, collectors or None,
         f"{elapsed:.1f} s", result.get("workers_note")]
return f"{name}: " + ", ".join(p for p in parts if p)
```

`collectors_failed_line` returns `""` when no collector failed, so the count appears only
for groups with failed collectors (in practice `findings` groups); it travels in the group
line, which the merged summary (above) keeps — no per-group summary text is joined in.
`toolkit_pytest.py` already imports `collectors_failed_line` and `RunStatus` (step 2).

## DATA

Summary example (group 3 timed out):

```
unit: 812 tests, ok, 301.2 s, workers: 4 (config.toml)
git_integration: 14 tests, findings, 40.0 s
integration: timed out, 1800.0 s
Not run: textual_integration

Pytest run reported an error.
Pytest run did not complete.
Problems:
Subprocess timed out after 1800 seconds. ...
Command: ...
```

## Tests (write first)

### `tests/test_toolkit_test.py` — existing unattended tests

- `test_unattended_passes_markers_and_strict_markers_off`: also patch
  `mcp_tools_py.toolkit._registered_markers` with `return_value=[]`; patch
  `check_code_with_pytest` at `mcp_tools_py.toolkit_pytest.check_code_with_pytest`.
  The assertions stay as they are: with no registered markers the unit filter equals
  `UNATTENDED_EXCLUDED_MARKERS`.
- `test_unattended_in_strict_marker_project_is_ok`: patch `_registered_markers` with
  `return_value=[]` (real pytest run otherwise).
- `_pytest_timeout` helper (used by `TestRunTestTimeout`): patch `_registered_markers`
  with `[]`, and patch `check_code_with_pytest` at
  `mcp_tools_py.toolkit_pytest.check_code_with_pytest` when `depth == "unattended"`,
  else at `mcp_tools_py.toolkit.check_code_with_pytest`.

### `tests/test_toolkit_unattended.py` — new class `TestRunUnattended`

Drive through `PythonToolkit().run(ActionRequest(action="test", depth="unattended", ...))`
with `patch("mcp_tools_py.toolkit._registered_markers", return_value=[...])` and
`patch("mcp_tools_py.toolkit_pytest.check_code_with_pytest", side_effect=[...])`. Build
results with `tests._pytest_results.make_pytest_results` and a small `PytestReport`
helper (as in `tests/test_toolkit_test.py`).

- calls happen in plan order with the plan's `markers`, each with
  `extra_args == ["-o", "strict_markers=false"]` and the same `timeout_seconds` (1800)
- one group skipped ("No Tests Found"), others pass → `ok`, all groups called, the
  skipped line says `0 tests, skipped`
- every group skipped → `skipped`
- second of three groups returns `timed_out=True` with an ERROR verdict → `error`; third
  group not called; summary has the first group's line, `timed out`, `Not run: <third>`
  and the error text (`Subprocess timed out`, `Command:`); first group's findings kept
- one group returns a SUSPICIOUS verdict (report with `collected=2`, no outcomes),
  another passes → `ok`; the SUSPICIOUS group's line reads `2 tests, ok (not verified)`
- a group whose report has a failed collector → `findings`; its line carries
  `collectors_failed_line`'s count (`1 collector failed`)
- findings in one group, ok in another → `findings`; `fix_text` names the failing test
- the same xdist finding (`pytest|collection|xdist`) in two groups → one finding
- `_registered_markers` returns a string → `error` with that string, pytest not called
- `caplog.at_level(logging.INFO, logger="mcp_tools_py.toolkit_pytest")`: the plan record
  comes first, then one record per finished group

### `tests/test_toolkit_unattended.py` — new class `TestRunUnattendedRealRun`

One real run (no patches): a temp project whose `pyproject.toml` registers
`integration` and `git_integration` under `[tool.pytest.ini_options] markers`, with
`tests/test_x.py` holding a plain test, a test marked with both markers, and an
`llm_integration` test that asserts False (not registered). Assert `status == "ok"` and
that the summary's group lines count 1 + 1 + 0 tests (unit, `integration`, then
`git_integration` skipped) — the two-marker test runs once and the unregistered excluded
marker stays excluded.

## Docs

- `docs/pyproject-configuration.md`, table under "Keys name programs, not MCP tools":
  add a row `toolkit test@unattended` | `(1 + number of non-excluded *integration
  markers) × pytest-timeout`, plus one `pytest --markers` read under `pytest-timeout`.
- `docs/upgrade-notes.md`: new entry at the top, `## Toolkit test@unattended runs one
  pytest invocation per marker group (#315)` — groups, timeout per group, stop on
  error/timeout with "Not run", summary line per group; `quick`/`standard`/`full` and
  `check_instructions.unattended` unchanged.
