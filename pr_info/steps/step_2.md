# Step 2 — Move pytest result helpers into `toolkit_pytest.py` (no behaviour change)

## LLM prompt

Read `pr_info/steps/summary.md` for context, then implement this step
(`pr_info/steps/step_2.md`) only. This is a pure refactor: the existing tests are the
safety net and must pass **unchanged**. Use `mcp__mcp-tools-py__move_symbol` for the
moves where it works. Run `run_pylint_check`, `run_pytest_check(markers=["not integration"])`,
`run_mypy_check` and `run_lint_imports_check`; all must pass. Run `run_format_code`, then
commit with one commit for this step.

## WHERE

- Create `src/mcp_tools_py/toolkit_pytest.py` (module docstring: the pytest side of
  PythonToolkit's `test` action — mapping a `check_code_with_pytest` result onto an
  `ActionResult`).
- Modify `src/mcp_tools_py/toolkit.py`.
- Modify `.importlinter`: under `[importlinter:contract:mcp_coder_utils_isolation]`
  `ignore_imports`, add `mcp_tools_py.toolkit_pytest -> mcp_coder_utils`.
- Modify `docs/architecture/architecture.md` line ~142: the `mcp_coder_utils` rule names
  "`toolkit` and `toolkit_checks`" — make it "`toolkit`, `toolkit_checks` and
  `toolkit_pytest`".

## WHAT

Move unchanged from `toolkit.py` to `toolkit_pytest.py`:

- `_FAILED_OUTCOMES`, `_XDIST_KEY`, `_COLLECTION_INTERRUPTED`
- `_test_failure_summary(test: Test) -> str`
- `_collector_findings(report: PytestReport) -> list[Finding]`
- `_is_collection_error(report: PytestReport, verdict: RunVerdict) -> bool`

New in `toolkit_pytest.py`:

```python
def pytest_action_result(result: dict[str, Any]) -> ActionResult:
    """Map a `check_code_with_pytest` result onto an ActionResult (no notes, no raw)."""
```

Its body is the part of today's `_run_test` from `verdict = result["verdict"]` /
`report = result.get("test_results")` through the `_result_from_findings(...)` call,
**excluding** the coverage handling and `_with_note`:

- "No Tests Found" → `ActionResult(status="skipped", summary="\n".join(verdict.problems))`
- unknown / non-collection ERROR → `ActionResult(status="error", summary=format_error_text(report, verdict))`
- FAILED without findings → `ActionResult(status="error", summary=failed_summary)`
- otherwise → `_result_from_findings(...)` exactly as today.

Move its docstring `Returns:` wording from `_run_test` (the status rules part).

## HOW

`toolkit_pytest.py` imports what the moved code needs: `Any`; `ActionResult`, `Finding`
from `mcp_coder_utils.toolkit`; `PytestReport`, `Test`; `XDIST_MARKER`,
`collectors_failed_line`; `XDIST_HINT`, `RunStatus`, `RunVerdict`, `cap_problems`,
`format_error_text`, `format_suspicious_text`; `_result_from_findings` from
`mcp_tools_py.toolkit_checks`. It must **not** import `mcp_tools_py.toolkit`.

`toolkit.py` imports `pytest_action_result` from `mcp_tools_py.toolkit_pytest` and drops
imports that became unused. `_run_test` keeps the `check_code_with_pytest` call, the notes
and the coverage start/finish; the tail becomes:

## ALGORITHM (`_run_test` tail)

```
result = check_code_with_pytest(...)                     # unchanged call
note = workers_note + test_paths_note (unchanged)
verdict, report = result["verdict"], result.get("test_results")
finished = finish_coverage_run(...) if coverage_run else None   # unchanged
action_result = pytest_action_result(result)
if finished and finished.data is not None and action_result.status in ("ok", "findings"):
    action_result.raw = digest + notes                   # same paths as today
return _with_note(action_result, note)
```

The status guard keeps `raw` on exactly the paths that set it today (the early `skipped`
/ `error` returns never set it).

## Tests

No new tests; every existing test (notably `tests/test_toolkit_test.py`,
`tests/test_toolkit_workers.py`, `tests/test_toolkit_saved_coverage.py`,
`tests/test_toolkit_warnings_count.py`) passes without edits. `toolkit.py` ends well
below 750 lines (check with `check_file_size`).

## DATA

`pytest_action_result` returns an `ActionResult` with `status` in
`"ok" | "findings" | "error" | "skipped"`, `summary`, and for `findings` the
`findings` list and `fix_text`.
