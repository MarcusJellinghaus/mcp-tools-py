# Step 3: `run_tests` and `check_code_with_pytest` return `PytestRun`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_3.md`). The issue requires the return type, all its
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

```python
def _build_command(
    project_dir: str, test_folder: str | None, python_executable: str,
    markers: list[str] | None, verbosity: int, extra_args: list[str] | None,
    report_file_arg: str, skip_default_test_folder: bool,
) -> list[str]: ...          # today's command building, same order

def _build_env(env_vars: dict[str, str] | None, venv_bin: str | None) -> dict[str, str]: ...
                             # env_vars + PYTEST_SUBPROCESS_DEPTH + PATH prefix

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

- `run_tests`: `mkdtemp` → `_build_command` → `shown_command` (without the
  report file argument) → `_build_env` → `try: execute_command(...)` then
  `return _interpret(...)` `finally:` remove the temp folder unless
  `keep_temp_files`. The nested-pytest warning and debug logs stay.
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
    note = pytest_config_problem(...) or resolve_test_paths(...)[1]  # as today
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
    exit_code: int | None = None, **notes: Any,
) -> PytestRun
```

Verdict defaults to `RunVerdict(status, problems or [], 0)`. With neither
`report` nor `failure`: an ERROR status gets
`RunFailure(FailureKind.ERROR, first problem or "")`; any other status gets a
minimal `PytestReport` whose `Summary` comes from `summary` (`collected`,
`total` default to `collected`, `duration` goes to the report). Callers rename
`test_results=` to `report=` and drop `summary_text=`; assertions on a
hand-set `summary_text` change to what `get_test_summary` renders.

Change:

- `tests/test_code_checker/test_runners.py`,
  `tests/test_code_checker_pytest/test_runners.py`,
  `tests/test_code_checker_pytest/test_test_paths_runner.py`: the ~13
  `pytest.raises` blocks become checks of the returned `PytestRun`
  (`failure.kind`, `failure.message`, `verdict.problems`, `exit_code`).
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
- `TestRunTestPathsNote.test_skipped` (`test_toolkit_test.py`): a NO_TESTS
  failure without a report instead of a report with exit 5.
- Delete with their branches: "Invalid test summary format"
  (`test_final_validation.py`), FAILED without a report, PASSED
  "All N tests passed successfully" (`test_server_params.py`,
  `test_code_checker_pytest/test_reporting.py`), SUSPICIOUS without a report.

New, `tests/test_code_checker_pytest/test_runner_failures.py` (patch
`execute_command`, `os.path.isfile`, `read_file`, `parse_pytest_report` in
`runners`):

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

New, `tests/test_toolkit_test_errors.py`: "No Tests Found" in the output of a
failed run is `error`, once as an exit-4 failure without a report, once as a
report with an ERROR verdict and exit code 2.

Slow or integration tests exercising this step (run once, `integration`
marker): `tests/test_code_checker_pytest/test_integration_collection_errors.py`,
`test_integration_extra_args.py`, `test_integration_marker_hint.py`,
`test_integration_workers.py`, `test_integration_xdist_collection.py`; also
the real-subprocess tests in `tests/test_code_checker/test_runners.py`.

## Precondition

If `src/mcp_tools_py/toolkit.py` or `src/mcp_tools_py/toolkit_pytest.py` would
exceed 750 lines after this step, write one line to `pr_info/.blocked.txt` and
stop. A test file that would exceed 750 lines gets its new tests in
`test_runner_failures.py` instead.
