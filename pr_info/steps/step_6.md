# Step 6 — `test@quick/standard/full` error and skipped summaries

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_6.md`.
> Write the tests first, then the code. Steps 1–5 are done. `ok`/`findings`
> summaries keep their current shape. `run_unattended` is changed in step 8,
> but it must keep working after this step (pass `context` through). One commit.

## WHERE

- `src/mcp_tools_py/toolkit_pytest.py` — `pytest_action_result`
- `src/mcp_tools_py/toolkit.py` — `_run_test`
- Tests: `tests/test_toolkit_test.py`, `tests/test_toolkit_workers.py`

## WHAT

```python
def pytest_action_result(
    result: dict[str, Any], context: ToolContext, label: str = "pytest"
) -> ActionResult: ...

def _headline(label: str, head: str, detail: str = "") -> str:
    """`_named(label, head)`, plus ` - <detail>` when detail is set."""
```

`_named` and `timeout_text` are imported from `toolkit_checks`; `_last_line`
already exists in `toolkit_pytest`.

## HOW

Only the `error` and `skipped` branches of `pytest_action_result` change:

| Case | summary | raw |
|------|---------|-----|
| `result.get("timed_out")` | `f"{label} {timeout_text(context, 'pytest')}"` | `format_error_text(report, verdict)` |
| No Tests Found (skipped) | `_headline(label, result.get("error_message") or problems[0])` | `"\n".join(problems)` |
| ERROR, `report is None` (exception) | `_headline(label, error_message or problems[0], _last_line(stderr or ""))` | `format_error_text(report, verdict)` |
| ERROR with a report | `_headline(label, f"exit code {code} ({meaning})", _last_line(*reversed(problems)))` | `format_error_text(report, verdict)` |
| FAILED without findings | `_headline(label, summary_text + (f" {count_line}" if count_line else ""), _last_line(*reversed(problems)))` | `failed_summary` |

(`meaning = get_pytest_exit_code_info(code)[0]`; `_last_line` takes the last
non-empty line of the first non-blank output, so pass the problems in reverse
order to get the last problem's last line.) Use `.get()` for the new keys —
hand-built test results don't have them. `run_unattended` passes `context` and
keeps its current behaviour otherwise.

`_run_test`:
- `pytest_action_result(result, context)`
- for `error`/`skipped`: `summary = "; ".join(_one_line(p) for p in [summary, workers_note, test_paths_note] if p)`; for others keep `_with_note`.
- coverage-source error at `full`: `resolve_coverage_source(project_dir, None, hint=False)`; return `ActionResult(status="error", summary=_named("pytest", sources))`.

## ALGORITHM

```
if result.get("timed_out"): headline = f"{label} {timeout_text(context, 'pytest')}"
elif skipped:               headline = _headline(label, error_message or problems[0])
elif report is None:        headline = _headline(label, error_message or problems[0], _last_line(stderr or ""))
else:                       headline = _headline(label, f"exit code {code} ({meaning})", _last_line(*reversed(problems)))
return ActionResult(status, summary=headline, raw=<details>)
```

## DATA

- quick timeout → `"pytest timed out after 300 s (pytest default 300 s); workers: 4 (config.toml)"`
- standard timeout → `"pytest timed out after 1800 s (test default 1800 s)"`
- skipped → `"pytest: No Tests Found: Pytest did not find any tests to run.; NOTE"`
- FAILED without findings → `"pytest: Collected 0 tests in 0.0 seconds - some problem"`
- No `PROBLEMS_HINT`, `XDIST_HINT`, `Command:` or `"Pass coverage_source"` in any summary.

## Tests (write first)

`tests/test_toolkit_test.py` (mock `mcp_tools_py.toolkit.check_code_with_pytest`):
- **Done when:** quick timeout (`timed_out=True`) → summary ==
  `"pytest timed out after 300 s (pytest default 300 s)"`; standard and full
  timeouts → `"… 1800 s (test default 1800 s)"`; one with
  `pytest-timeout = 42` in tmp pyproject → `"pytest timed out after 42 s (pytest-timeout = 42 in pyproject.toml [tool.mcp-tools-py]; test default 1800 s)"`.
  No `\n` in any summary; `raw` contains the `Command:` problem.
- **Done when:** skipped (`"No Tests Found: …"`, `stdout`, `Command:`) → one
  line, starts with `"pytest: No Tests Found"`, `Command:` only in `raw`.
- exception error with `error_message="Usage Error: …"`, `stderr="…\nERROR: Unknown marker"` →
  `"pytest: Usage Error: … - ERROR: Unknown marker"`.
- xdist problem → no `XDIST_HINT` in summary.
- Update pinned tests: `test_failed_without_collector_keeps_summary` (new exact
  text), `test_error_no_tests_found_is_skipped` (headline + raw),
  `TestRunTestPathsNote.test_skipped/test_error/test_failed_without_findings`
  (summary ends with `"; NOTE"`; `test_passed` unchanged).
- `tests/test_toolkit_workers.py`: `test_error_carries_workers_note` and
  `test_skipped_carries_workers_note` → summary ends with `f"; {_NOTE}"`, no `\n`.
- full coverage-source error → starts with `"pytest: Error resolving coverage source"`, no `"Pass coverage_source"`.
