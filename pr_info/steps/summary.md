# Summary: one typed result for a pytest run (#374)

## Goal

`check_code_with_pytest` and `run_tests` return one typed object, `PytestRun`,
instead of raising an exception with six attached attributes (`run_tests`) and
returning a `dict[str, Any]` whose keys differ between success and failure
(`check_code_with_pytest`). Expected failures are values, not exceptions.

Reply texts, toolkit status and log records stay the same, with two intended
exceptions:

1. **False `skipped` becomes `error`.** The toolkit reports `skipped` only for a
   run without tests (`FailureKind.NO_TESTS`), no longer whenever
   "No Tests Found" appears in some problem text (broken `conftest.py` output,
   a `pytest.exit` message, the project path). In `test@unattended`, such a
   group now stops the later groups, as every `error` does.
2. **`error_type`** in the error records "Pytest execution failed" (runner) and
   "Pytest code check failed" (`check_code_with_pytest`) holds the failure kind
   (`"timeout"` or `"error"`; NO_TESTS writes no error record) instead of an
   exception class name.
   Messages, levels, number and order of the records stay.

## Architectural / design changes

### New types, in `code_checker_pytest/verdict.py`

`PytestRun` can't go into `models.py` (import cycle with `verdict.py`), and a
new module isn't needed: the types sit next to `RunVerdict`.

```python
class FailureKind(StrEnum):
    TIMEOUT = "timeout"
    NO_TESTS = "no_tests"
    ERROR = "error"


@dataclass(frozen=True)
class RunFailure:
    """Why a pytest run produced no usable report."""

    kind: FailureKind
    message: str                          # without the " stderr: … stdout: …" detail
    stderr: str | None = None             # pytest's full stderr, None before pytest ran
    marker_error: str | None = None       # pytest's ERROR: line for a bad -m (exit 4)
    skip_report: PytestReport | None = None  # parsed report of an exit-5 run


@dataclass(frozen=True)
class PytestRun:
    """The outcome of one pytest run; exactly one of report and failure is set."""

    verdict: RunVerdict
    exit_code: int | None                 # pytest's real exit code, None without one
    report: PytestReport | None = None
    failure: RunFailure | None = None
    test_paths_note: str | None = None
    workers_note: str | None = None
    workers_serial: bool = False


def is_collection_error(report: PytestReport, verdict: RunVerdict) -> bool: ...
```

Design rules:

- **Exactly one of `report` and `failure`.** The runner has two constructors:
  success (`report` set, verdict from `classify_run`) and the failure builder
  (`failure` set). A report with an ERROR verdict has `failure=None`. No
  runtime check (`__post_init__`); construction guarantees it.
- **Failure verdict.** `RunVerdict(ERROR, [message + detail, "Command: <cmd>"], 0)`,
  or `[message]` when pytest never started. `verdict.exit_code` stays 0
  so `format_error_text` prints no extra "Exit code" line; the real code is
  `PytestRun.exit_code` (used by `marker_notes`). The stderr/stdout detail and
  the command exist only inside `verdict.problems`; `RunFailure` doesn't store
  them, so nothing has to strip them again (`removesuffix` goes away).
- **No `summary` / `summary_text` fields.** With PASSED, FAILED and SUSPICIOUS
  there is always a report, so callers use `report.summary`,
  `report.duration` and `get_test_summary(report)` directly.
- **Notes.** `run_tests` returns empty notes; `check_code_with_pytest` fills
  `test_paths_note`, `workers_note`, `workers_serial` with
  `dataclasses.replace`, on success and on failure.
- **`is_collection_error`** (was `_is_collection_error` in `toolkit_pytest.py`,
  with `_COLLECTION_INTERRUPTED`) moves to `verdict.py` and becomes public, so
  #360 can use it. It is true for every ERROR verdict with exit code 1.

### `run_tests` (`code_checker_pytest/runners.py`)

Name and signature stay; the return type becomes `PytestRun`. It becomes:
build the command → build the environment → execute → interpret, all inside
one `try` whose `finally` removes the temporary folder (so a `ValueError` from
`resolve_test_paths` while building the command can't leak it).

- `_build_command(...) -> list[str]` and `_build_env(env_vars, venv_bin) -> dict[str, str]`,
  extracted first in step 3 without a behaviour change.
- `_interpret(...) -> PytestRun` checks in this order: timeout (before
  `execution_error`, a timeout sets both), `execution_error`, exit 5
  (`NO_TESTS`, report read before clean-up), exit 3 / 4 / > 5, no report file
  (missing pytest: message is the tool error, no detail, `stderr` set), report
  unreadable (`ERROR`, `message=str(e)`, no detail, with command, stderr and
  exit code), success.
- `_failed(...) -> PytestRun`: the one failure builder. It logs the error and
  the warning record (not for `NO_TESTS`) and builds the failure verdict.
- Removed: `ProcessResult`, the six `_*_ATTR` constants, the nested `try`
  blocks, the `except Exception as e: raise e`.
- Kept as names in `runners.py` (tests patch them there): `execute_command`,
  `read_file`, `parse_pytest_report`, `os.path.isfile`, `resolve_test_paths`.

### `check_code_with_pytest`

Returns `PytestRun`. Catches only unforeseen exceptions, once (e.g. a bad
`testpaths` before pytest starts): they become `RunFailure(ERROR, str(e))`
with verdict problems `[str(e)]`, no command, and exactly one error record.
Logs "Pytest code check failed" for every failure except `NO_TESTS`.

### Callers

`run_pytest_check` (`checker_tools/pytest_tool.py`),
`CheckerTools._format_pytest_result_with_details` (`checker_tools/__init__.py`),
`_run_test` (`toolkit.py`) and `toolkit_pytest.py` read `PytestRun` fields
instead of dict keys. `_error_action` decides `skipped` by
`failure.kind is FailureKind.NO_TESTS` and a timeout by `FailureKind.TIMEOUT`.
The coverage code only receives `run.report` / `run.verdict`; restructuring it
and the reply belongs to #368. `should_show_details` stays in `reporting.py`;
`_format_pytest_result_with_details` uses `show_details` directly.

Branches that can't happen any more are deleted with their tests:
"Error: Invalid test summary format", FAILED without a report, the PASSED
fallback "All N tests passed successfully", SUSPICIOUS without a report.

Not changed: no `ToolFailure` (that is #360), no common runner for all checkers.

## Files

Modified (source):

- `src/mcp_tools_py/code_checker_pytest/verdict.py` — new types, `is_collection_error`
- `src/mcp_tools_py/code_checker_pytest/runners.py` — `run_tests`, `check_code_with_pytest`
- `src/mcp_tools_py/checker_tools/pytest_tool.py`
- `src/mcp_tools_py/checker_tools/__init__.py`
- `src/mcp_tools_py/toolkit.py`
- `src/mcp_tools_py/toolkit_pytest.py`

Modified (docs):

- `docs/architecture/architecture.md` — drop `ProcessResult`, name `PytestRun`
- `docs/upgrade-notes.md` — new entry for the two behaviour changes

Modified (tests):

- `tests/_pytest_results.py` — `make_pytest_results` returns `PytestRun`
- `tests/test_code_checker_pytest/test_verdict.py`
- `tests/test_code_checker/test_runners.py`, `tests/test_code_checker/test_reporting.py`
- `tests/test_code_checker_pytest/`: `test_runners.py`, `test_test_paths_runner.py`,
  `test_workers_runner.py`, `test_reporting.py`, `test_config_notes_reply.py`,
  `test_output_budget.py`, `test_report_tail_reply.py`, `test_coverage_merge.py`,
  `test_coverage_reuse.py`, `_coverage_report.py`, and the integration files
  `test_integration_collection_errors.py`, `test_integration_extra_args.py`,
  `test_integration_marker_hint.py`, `test_integration_workers.py`,
  `test_integration_xdist_collection.py`, `test_integration_env.py`,
  `test_integration_show_output.py`
- `tests/`: `test_checker_tools_formatting.py`, `test_checker_tools_exit5.py`,
  `test_final_validation.py`, `test_server_params.py`, `test_error_transparency.py`,
  `test_pytest_tool_workers.py`, `test_pytest_tool_combine.py`, `test_pytest_tool_reuse.py`,
  `test_toolkit_test.py`, `test_toolkit_test_errors.py`, `test_toolkit_workers.py`,
  `test_toolkit_unattended.py`, `test_toolkit_markers.py`, `test_toolkit_environment.py`,
  `test_toolkit_saved_coverage.py`, `test_toolkit_warnings_count.py`,
  `tests/test_tool_availability/test_handler_short_circuit.py`

New tests for the return values and log records of the failure paths of
`run_tests` / `check_code_with_pytest` go into
`tests/test_code_checker_pytest/test_runners.py`. Only if that would take it
past 750 lines is `tests/test_code_checker_pytest/test_runner_failures.py`
created for them.

No new source module, so no `.importlinter` / `tach.toml` change.

## Steps

1. Tests only: hand-built result dicts in toolkit tests → `make_pytest_results`.
2. Add the types and `is_collection_error` to `verdict.py`; `toolkit_pytest.py` imports it.
3. Extract `_build_command` and `_build_env` from `run_tests`; no behaviour change, existing tests cover it.
4. `run_tests` / `check_code_with_pytest` return `PytestRun`; callers, test helper and tests follow (one commit, as the issue requires).
5. Docs: `architecture.md`, `upgrade-notes.md`.
