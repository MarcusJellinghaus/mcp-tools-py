# Step 4: `run_tests` and `check_code_with_pytest` return `PytestRun`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_4.md`). The issue requires the return type, all its
callers and the test helper to change in this one commit. Write the new and
changed tests first, then the code. Commit once when the checks pass.

## WHERE

Source:

- `src/mcp_tools_py/code_checker_pytest/runners.py`
- `src/mcp_tools_py/checker_tools/pytest_tool.py`
- `src/mcp_tools_py/checker_tools/__init__.py`
- `src/mcp_tools_py/toolkit.py`
- `src/mcp_tools_py/toolkit_pytest.py`

Tests: see TESTS.

## WHAT

### `runners.py`

Keep imported under these names (tests patch them here): `execute_command`,
`read_file`, `parse_pytest_report`, `os` (for `os.path.isfile`),
`resolve_test_paths`. Keep `_build_error_detail`, `MARKER_ERRORS`,
`marker_error_line`, `_read_report`. Delete `ProcessResult`, the six `_*_ATTR`
constants and the import of `get_test_summary` if unused.

`_build_command` and `_build_env` already exist (step 3) and don't change.

```python
def _failed(
    kind: FailureKind, message: str, detail: str, *, command: list[str],
    shown_command: str, project_dir: str, exit_code: int | None = None,
    stderr: str | None = None, marker_error: str | None = None,
    skip_report: PytestReport | None = None,
) -> PytestRun: ...          # the one failure builder (logs + builds)

def _interpret(
    result: CommandResult, command: list[str], shown_command: str,
    report_file: str, project_dir: str, python_executable: str, timeout_seconds: int,
) -> PytestRun: ...

def run_tests(...same signature...) -> PytestRun
def check_code_with_pytest(...same signature...) -> PytestRun
```

`CommandResult` comes from `mcp_tools_py.utils.subprocess_runner` (the shim).

### Callers

- `pytest_tool.py`: `run = check_code_with_pytest(...)`; read `run.workers_note`,
  `run.workers_serial`, `run.verdict`, `run.report`, `run.test_paths_note`;
  `marker_notes(effective, run.exit_code, run.failure.marker_error if run.failure else None)`.
  `_defaults_may_explain(run: PytestRun, ...)` reads counts from
  `run.report.summary` (no report → treat collected/deselected as 0; the
  verdict is ERROR then and returns True first anyway). The completion log
  reads `passed`/`failed`/`error`/`collected` from `report.summary` and
  `duration` from `report.duration`; the error record keeps
  `verdict.problems` and `verdict.exit_code`. Coverage code: pass
  `run.report`, `run.verdict` where it used the dict values; nothing else
  there changes (#368).
- `checker_tools/__init__.py`: `_format_pytest_result_with_details(self, run: PytestRun, ...)`.
  `summary_text = get_test_summary(report) + warnings_part(report)` when a
  report exists, else `""`. Delete the "Invalid test summary format" branch,
  the PASSED "All N tests passed successfully" fallback, the FAILED
  "no report" condition (keep `not show_details`; drop the
  `should_show_details` import, the function itself stays in `reporting.py`),
  and SUSPICIOUS without a report (`format_suspicious_text(report.summary.collected,
  report.summary.deselected)`). Test `report is not None` together with the
  status so mypy narrows and anything else falls through to the error text.
  The skip block reads `run.failure.skip_report`.
- `toolkit.py` `_run_test`: `notes = [run.workers_note, run.test_paths_note]`,
  `verdict = run.verdict`, `report = run.report`,
  `pytest_action_result(run, context)`. Must not grow the file past 750 lines.
- `toolkit_pytest.py`:
  - `pytest_action_result(run: PytestRun, context, label="pytest")`:
    `summary_text = get_test_summary(report)`; rest unchanged.
  - `_error_action(run: PytestRun, context, label)`:
    `error_message = failure.message if failure else first problem`;
    timeout ⇔ `failure.kind is FailureKind.TIMEOUT`; skipped ⇔
    `failure.kind is FailureKind.NO_TESTS` (no more text search);
    no report → `_last_line(failure.stderr or "")`.
  - `_group_line(name, run, status, elapsed)`: "timed out" ⇔ TIMEOUT kind;
    `run.workers_note`.
  - `run_unattended`: `paths_note or run.test_paths_note`.
  - Update docstrings that say "result" / dict to `PytestRun`.

## HOW

- `run_tests`: `mkdtemp`, then one `try:` holding `_build_command` →
  `shown_command` (without the report file argument) → `_build_env` →
  `execute_command(...)` → `return _interpret(...)`, and its `finally:`
  removes the temp folder unless `keep_temp_files`. `_build_command` and
  `_build_env` must sit inside this `try`: a `ValueError` from
  `resolve_test_paths` (bad `testpaths`) propagates to
  `check_code_with_pytest` but can't leak the temp folder. The nested-pytest
  warning and debug logs stay.
- `_failed` builds `RunVerdict(RunStatus.ERROR, [message + detail,
  f"Command: {shown_command}"], 0)` and the `PytestRun(verdict, exit_code,
  failure=RunFailure(kind, message, stderr or None, marker_error, skip_report))`.
  Unless `kind is NO_TESTS` it first logs, as today:
  `logger.error("Pytest execution failed", extra={"error": message + detail,
  "error_type": kind.value, "project_dir": ..., "command": " ".join(command)})`
  then `logger.warning("Error during pytest execution: folder=%s command=%s", ...)`.
- `check_code_with_pytest`: effective config and worker plan as today; then

```python
note = None
try:
    if skip_default_test_folder or test_folder is not None:
        note = pytest_config_problem(project_dir)  # explicit paths: no resolve_test_paths
    else:
        _, note = resolve_test_paths(project_dir, test_folder)
    run = run_tests(...)
except Exception as e:  # unforeseen only; expected failures are values
    run = PytestRun(RunVerdict(RunStatus.ERROR, [str(e)], 0), None,
                    failure=RunFailure(FailureKind.ERROR, str(e)))
if run.failure is not None and run.failure.kind is not FailureKind.NO_TESTS:
    logger.error("Pytest code check failed", extra={"error": run.verdict.problems[0],
                 "error_type": run.failure.kind.value, "project_dir": ..., "test_folder": ...})
return replace(run, test_paths_note=note, workers_note=plan.note, workers_serial=plan.serial)
```

  Keep the success debug log "Pytest code check completed" (from `run.report`).

## ALGORITHM — `_interpret`

```
detail = _build_error_detail(stdout, stderr); code = result.return_code
if timed_out: warn; return _failed(TIMEOUT, f"Subprocess timed out after {t} seconds.", detail)
if execution_error: return _failed(ERROR, execution_error, detail)
if code == 5: return _failed(NO_TESTS, "No Tests Found: Pytest did not find any tests to run.", detail, exit_code=5, skip_report=_read_report(file))
ctx = create_error_context(code, combined) if code else None; exists = os.path.isfile(file)
code 1/2 without file: warn (as today); 3: warn, ERROR "<INTERNALERROR lines>\nInternal Error: …."; 4: warn, ERROR "Usage Error: …." with marker_error_line(stderr); >5: warn, ERROR "Plugin Error: …."
no file: warn; tool error → _failed(ERROR, tool_error, ""); else _failed(ERROR, "Test execution completed but no report file …", detail)
try parse_pytest_report(read_file(file)) except (OSError, ValueError, KeyError, TypeError) as e: _failed(ERROR, str(e), "")
report.error_context = ctx; return PytestRun(classify_run(report), code, report=report)
```

Every `_failed` after execution passes `exit_code=code` (None for timeout and
`execution_error`) and `stderr=result.stderr`. Message texts and warning log
texts are exactly today's.

## DATA

`PytestRun` as in the summary. On a failure:
`verdict == RunVerdict(ERROR, [message + detail, "Command: …"], 0)`; for an
unforeseen exception `[str(e)]` with no command, `exit_code=None`,
`stderr=None`.

## TESTS

Helper `tests/_pytest_results.py`:

```python
def make_pytest_results(
    status: RunStatus = RunStatus.PASSED, problems: list[str] | None = None, *,
    summary: dict[str, Any] | None = None, report: PytestReport | None = None,
    failure: RunFailure | None = None, verdict: RunVerdict | None = None,
    exit_code: int | None = None, test_paths_note: str | None = None,
    workers_note: str | None = None, workers_serial: bool = False,
) -> PytestRun
```

Verdict defaults to `RunVerdict(status, problems or [], 0)`. With neither
`report` nor `failure`: an ERROR status gets
`RunFailure(FailureKind.ERROR, first problem or "")`; any other status gets a
minimal `PytestReport` whose `Summary` comes from `summary` (`collected`,
`total` default to `collected`, `duration` goes to the report). Callers rename
`test_results=` to `report=` and drop `summary_text=`; assertions on a
hand-set `summary_text` change to what `get_test_summary` renders.

Callers passing keys `PytestRun` doesn't have map them onto `failure=`:

- `timed_out=True` → `failure=RunFailure(FailureKind.TIMEOUT, message)`, where
  `message` is the first problem (e.g. "Subprocess timed out after 1800
  seconds."): `_timed_out()` in `test_toolkit_unattended.py` and
  `_timeout_results()` in `test_toolkit_test_errors.py`.
- `error_message=` / `stderr=` →
  `failure=RunFailure(FailureKind.ERROR, message, stderr=...)` (`stderr=None`
  for `""` or `None`): the call near line 197 of `test_toolkit_unattended.py`
  ("Error running pytest: boom") and the dicts step 1 converted in
  `test_toolkit_test_errors.py`, e.g.
  `test_exception_error_names_last_stderr_line`.
- `skip_report=` → `failure=RunFailure(FailureKind.NO_TESTS, message,
  skip_report=...)`: the three
  `make_pytest_results(RunStatus.ERROR, [_NO_TESTS], skip_report=...)` calls
  in `tests/test_checker_tools_exit5.py`.
- `marker_error=` → `failure=RunFailure(FailureKind.ERROR, message,
  marker_error=...)` with `exit_code=4`: the `_results` helper in
  `tests/test_code_checker_pytest/test_config_notes_reply.py`.

Tests that today expect `skipped` from "No Tests Found" text in an ERROR
verdict are built with `failure=RunFailure(FailureKind.NO_TESTS, <message>)`
and no report, and keep asserting `skipped` — their assertions must not
change to `error`:

- `test_toolkit_test.py::TestRunTestPathsNote.test_skipped` (drop its report
  and exit 5; `test_paths_note="NOTE"` as a kwarg).
- `test_toolkit_test.py::TestRunTestVerdictMapping::test_error_no_tests_found_is_skipped`.
- `test_toolkit_test_errors.py::TestRunTestErrorSummaries::test_skipped_is_one_line_with_details_in_raw`
  (the verdict keeps `[problem, _COMMAND]`).
- `_skipped()` in `test_toolkit_unattended.py`.
- `test_toolkit_workers.py::TestWorkersNote::test_skipped_carries_workers_note`
  (drop its report and exit 5; `workers_note=_NOTE`).

Change:

- The unit tests that patch `runners.run_tests` (17 mock sites in
  `tests/test_code_checker/test_runners.py`,
  `tests/test_code_checker_pytest/test_runners.py`,
  `tests/test_code_checker_pytest/test_test_paths_runner.py`,
  `tests/test_code_checker_pytest/test_workers_runner.py`): a mock that sets
  `return_value = PytestReport(...)` (e.g. `test_code_checker_pytest/test_runners.py:218`,
  `:279`) returns `PytestRun(classify_run(report), code, report=report)`
  instead; a mock that raises an exception with attached attributes returns a
  `PytestRun` carrying the matching `RunFailure`. A mock raising a plain
  exception (the unforeseen path) stays as it is.
  `test_skip_report_from_attribute` (`test_code_checker_pytest/test_runners.py:162-174`)
  returns a `PytestRun` with
  `failure=RunFailure(FailureKind.NO_TESTS, <message>, skip_report=report)` and
  asserts `run.failure.skip_report is report`; remove the `_SKIP_REPORT_ATTR`
  import (line 17).
- `tests/test_code_checker/test_runners.py`,
  `tests/test_code_checker_pytest/test_runners.py`,
  `tests/test_code_checker_pytest/test_test_paths_runner.py`,
  `tests/test_error_transparency.py`: the ~13
  `pytest.raises` blocks become checks of the returned `PytestRun`
  (`failure.kind`, `failure.message`, `verdict.problems`, `exit_code`). In
  `test_error_transparency.py` the two `pytest.raises(RuntimeError)` blocks
  around `run_tests` (missing pytest; no report file) assert
  `failure.kind is FailureKind.ERROR` and the message they match today.
- Every test reading dict keys of the result (`["verdict"]`,
  `.get("test_results")`, …): `test_code_checker/test_reporting.py`,
  `test_code_checker_pytest/test_workers_runner.py`, `test_reporting.py`,
  `test_config_notes_reply.py`, `test_output_budget.py`,
  `test_report_tail_reply.py`, `test_coverage_merge.py`,
  `test_coverage_reuse.py`, `_coverage_report.py`, and in `tests/`:
  `test_checker_tools_formatting.py`, `test_checker_tools_exit5.py`,
  `test_final_validation.py`, `test_server_params.py`,
  `test_error_transparency.py`, `test_pytest_tool_workers.py`,
  `test_pytest_tool_combine.py`, `test_pytest_tool_reuse.py`, all
  `test_toolkit*.py` using the helper,
  `test_tool_availability/test_handler_short_circuit.py`.
- `tests/test_code_checker_pytest/test_integration_env.py` (five `run_tests`
  calls) and `tests/test_code_checker_pytest/test_integration_show_output.py`
  (one call) use the return value of `run_tests` as a `PytestReport`. Each
  test assigns `run = run_tests(...)`, asserts `run.failure is None`, then
  reads the report as `run.report` (e.g. `run.report.summary.passed`).
- The integration files in `tests/test_code_checker_pytest/` that read dict
  keys of the `check_code_with_pytest` result:
  `test_integration_collection_errors.py`, `test_integration_extra_args.py`,
  `test_integration_marker_hint.py`, `test_integration_workers.py`,
  `test_integration_xdist_collection.py`. Dict reads of the summary become
  `run.report.summary.<field>`, e.g. `results["summary"]["deselected"]`
  (`test_integration_extra_args.py:106`) → `run.report.summary.deselected`,
  `results["summary"]["passed"]` (`test_integration_marker_hint.py:206`) →
  `run.report.summary.passed`; `results["verdict"]` → `run.verdict`; other
  keys map onto the `PytestRun` / `RunFailure` fields of the same meaning.
- The NO_TESTS, TIMEOUT and ERROR conversions listed above.
- Delete with their branches: "Invalid test summary format"
  (`test_final_validation.py`), FAILED without a report, PASSED
  "All N tests passed successfully" (`test_server_params.py`,
  `test_code_checker_pytest/test_reporting.py`), SUSPICIOUS without a report.

New, in `tests/test_code_checker_pytest/test_runners.py` (patch
`execute_command`, `os.path.isfile`, `read_file`, `parse_pytest_report` in
`runners`). Only if adding them would take that file past 750 lines, put them
in a new `tests/test_code_checker_pytest/test_runner_failures.py` instead:

- timeout with `execution_error` also set → `TIMEOUT`, `exit_code is None`.
- exit 3 / 4 / 6 and "no report file": `message` has no stderr/stdout detail,
  `verdict.problems[0] == message + detail`, `problems[1]` starts with
  "Command: " and has no `--json-report-file=`, `verdict.exit_code == 0`,
  `exit_code` is pytest's, `stderr` is the full stderr; exit 4 with a bad -m
  sets `marker_error`.
- missing pytest (stderr "No module named pytest", no report file):
  `problems[0] == message` (no detail), `stderr` set.
- unreadable report (`parse_pytest_report` raises `ValueError("bad")`):
  `ERROR`, `message == "bad"`, `problems[0] == "bad"`, exit code and command set.
- exit 5: `NO_TESTS`, `skip_report` parsed, no ERROR or WARNING record from
  the runner; `check_code_with_pytest` logs no ERROR either.
- error records: "Pytest execution failed" and "Pytest code check failed"
  carry `error_type == "error"` / `"timeout"`, in today's order, with the
  warning between them.
- `check_code_with_pytest` with `resolve_test_paths` raising `ValueError`:
  `problems == [str(e)]`, exactly one ERROR record; `workers_note` and
  `test_paths_note` are set on a failure returned by `run_tests`.
- `run_tests` called directly with a bad `testpaths` (`resolve_test_paths`
  raising `ValueError`, `keep_temp_files=False`): the `ValueError` propagates
  and the `mkdtemp` folder no longer exists afterwards (patch
  `tempfile.mkdtemp` to return a folder under `tmp_path` and assert it is
  gone).

New, `tests/test_toolkit_test_errors.py`: "No Tests Found" in the output of a
failed run is `error`, once as an exit-4 failure without a report, once as a
report with an ERROR verdict and exit code 2.

Slow or integration tests exercising this step (run once, `integration`
marker): `tests/test_code_checker_pytest/test_integration_collection_errors.py`,
`test_integration_extra_args.py`, `test_integration_marker_hint.py`,
`test_integration_workers.py`, `test_integration_xdist_collection.py`,
`test_integration_env.py`, `test_integration_show_output.py`; also
the real-subprocess tests in `tests/test_code_checker/test_runners.py`.

## Precondition

If `src/mcp_tools_py/toolkit.py` or `src/mcp_tools_py/toolkit_pytest.py` would
exceed 750 lines after this step, write one line to `pr_info/.blocked.txt` and
stop. If adding the new runner tests would take
`tests/test_code_checker_pytest/test_runners.py` past 750 lines, they go into a
new `tests/test_code_checker_pytest/test_runner_failures.py`; otherwise no new
test file is created.
