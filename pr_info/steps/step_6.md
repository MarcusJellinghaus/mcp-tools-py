# Step 6 — pytest tool

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_6.md` exactly.
> Write the tests first, then the code. One commit for this step.

## Goal

`run_pytest_check` raises `ToolFailure` (with the full reply text) when the run could
not deliver: no report, no tests, unknown option, missing path, interruption without an
earlier failing test, refused arguments, `use_last_coverage_run` refusals, and
`coverage=True` without data when tests passed or `--collect-only` ran. Failing tests,
collection errors, fixture errors and a missed coverage threshold stay normal replies,
also when coverage data is missing for them.

## WHERE

- Modified: `src/mcp_tools_py/code_checker_pytest/verdict.py`,
  `src/mcp_tools_py/code_checker_pytest/coverage_store.py` (`format_last_run`),
  `src/mcp_tools_py/checker_tools/pytest_tool.py`
- New: `tests/test_code_checker_pytest/test_verdict_tool_error.py`,
  `tests/test_is_error/test_pytest_rows.py`

## WHAT

```python
# verdict.py
def run_is_tool_error(
    run: PytestRun,
    *,
    collect_only: bool,
    coverage_requested: bool,
    has_coverage_data: bool,
) -> bool:
    """True when the run could not deliver what was asked for (MCP isError).

    False for a run with a report and verdict PASSED or FAILED, SUSPICIOUS with
    --collect-only, or ERROR explained by collection errors; such a run is True only
    when coverage was requested, no data exists, and it passed or was --collect-only.
    """
```

`format_last_run(...) -> str` keeps its signature (tool-only); it raises `ToolFailure`
for "No saved coverage run…", "stale — rerun…" and the refusals of `narrow_files`.

## HOW

- `run_is_tool_error` uses `is_collection_error(report, verdict)` as it is (do not narrow
  it: a missed coverage threshold is an ERROR with exit 1 and must stay `false`). It
  reads no error text.
- `pytest_tool.py`:
  - `use_last_coverage_run` conflicts, `combine_with_previous` without coverage,
    unavailable pytest / distributions, and a `resolve_coverage_source` error string →
    `raise ToolFailure(<current text>)`.
  - With `coverage=True` (and not `use_last_coverage_run`): before resolving,
    `check_named_paths(project_dir, coverage_source, "coverage_source", folders_only=True)`;
    the message asks for a folder (package names such as `pkg` are refused):
    `Error: coverage_source not found or not a folder: pkg; name a folder path
    (package names are not accepted).`
    With `use_last_coverage_run`, nothing new is checked; `coverage_source=[]` still means
    "not narrowed".
  - `check_named_paths` for `extra_args` is **not** added (pytest reports missing paths
    itself; such runs have no report → true).
  - After the reply text `result` is fully assembled (notes, digest):
    `if run_is_tool_error(run, collect_only=sanitized.collect_only,
    coverage_requested=coverage, has_coverage_data=has_data): raise ToolFailure(result)`,
    where `has_data = finished is not None and finished.data is not None`. Set
    `finished = None` before the `if coverage_run is not None:` block, so the check
    also works when `coverage=False`.
  - Broad `except Exception`: add `except ToolFailure: raise` first; the broad branch
    raises `ToolFailure(f"{workers_note}\n\n{error_msg}" if workers_note else error_msg) from e`
    (workers note kept). The `finally` clean-up is unchanged.
- `check_code_with_pytest` and `finish_coverage_run` (shared with the toolkit) are not
  changed.
- Docstring: `Returns:` the result text; add `Raises: ToolFailure` with the cases above;
  `use_last_coverage_run` text: "fails with "stale — rerun" …".

## ALGORITHM

```
run_is_tool_error(run, collect_only, coverage_requested, has_coverage_data):
    report, status = run.report, run.verdict.status
    if report is None: return True
    passed_like = status is PASSED or (status is SUSPICIOUS and collect_only)
    ran = passed_like or status is FAILED or (status is ERROR and is_collection_error(report, run.verdict))
    if not ran: return True
    return coverage_requested and not has_coverage_data and passed_like
```

## DATA

`bool`. `PytestRun` gets no new field.

## TESTS (write first)

- `tests/test_code_checker_pytest/test_verdict_tool_error.py` (built `PytestRun` values,
  no pytest run): no report → true; PASSED/FAILED → false; SUSPICIOUS → true, with
  `collect_only` → false; ERROR exit 1 → false; ERROR exit 2 with "during collection" →
  false; ERROR exit 2 without it (interrupt) → true; coverage without data: PASSED →
  true, `collect_only` → true, FAILED → false, collection error → false; coverage with
  data, PASSED → false.
- `tests/test_is_error/test_pytest_rows.py` (real pytest on `tmp_path` projects, reuse
  `tests/_coverage_project.py` where it fits):
  - passing → false; failing → false; collection error beside a good file → false;
    no tests (exit 5) → true; `extra_args=["--no-such-option"]` → true;
    `extra_args=["missing_dir"]` → true; `--collect-only` → false;
  - `coverage=True` with a collection error, once with `extra_args=["-n", "0"]` and once
    with `["-n", "2"]` → false in both; only the serial (`-n 0`) run's text must say no
    coverage report was produced (under xdist pytest-cov usually still writes data and
    a digest is shown);
  - `coverage=True` without coverage data and tests passed (patch the coverage read,
    `read_coverage_report` as looked up in `pytest_tool.py`, to return `None`), and
    `coverage=True` with `extra_args=["--collect-only"]` and the same patch → true in
    both; the text still holds the full test result (the passed counts, resp. the
    collected test IDs) and says no coverage report was produced;
  - `coverage=True` passing → false; `coverage_source=["missing"]` → true;
    `coverage_source=["pkg"]` (package name, not a folder path) → true, text contains
    "coverage_source not found or not a folder: pkg; name a folder path (package names
    are not accepted).";
    `coverage_source=[]` → true;
  - `use_last_coverage_run=True` with nothing saved → true; with a refused narrowing → true;
  - `combine_with_previous=True` without `coverage` → true.
- Existing tests asserting the old texts: `tests/test_pytest_tool_coverage.py`,
  `tests/test_pytest_tool_reuse.py`, `tests/test_pytest_tool_combine.py`,
  `tests/test_pytest_tool_workers.py`, `tests/test_checker_tools_exit5.py`,
  `tests/test_checker_tools.py` (pytest parts), `tests/test_code_checker_pytest/`
  tool-level tests → `pytest.raises(ToolFailure)` / `ToolError`, asserting the same text.
- `tests/test_tool_availability/test_handler_short_circuit.py`:
  `test_pytest_unavailable_returns_error` and
  `test_pytest_json_report_missing_returns_error` → `pytest.raises(ToolError)` with
  the same unavailable text instead of a returned string (they call the tools through
  a real `ToolServer`: `_create_server` + `capture_tools`).
- Toolkit tests (`tests/test_toolkit_test*.py`, `tests/test_toolkit_saved_coverage.py`)
  pass unchanged.
- Slow or integration tests: none (real pytest runs here are unit-speed; no
  `integration` marker).
