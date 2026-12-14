# Step 3 — Show the `workers:` note in `run_pylint_check` and `check@*`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step
> (`pr_info/steps/step_3.md`) only. Make `get_pylint_prompt` return
> `(prompt, workers_note)`, prepend the note (plus a blank line) to
> `run_pylint_check`'s reply, and append it to pylint's summary in
> `toolkit_checks._run_pylint`. Update the existing tests for the new return
> type, add tests for the placement, then change the code. One commit.

## WHERE

- `src/mcp_tools_py/code_checker_pylint/reporting.py`
- `src/mcp_tools_py/checker_tools/pylint_tool.py`
- `src/mcp_tools_py/toolkit_checks.py`
- Tests: `tests/test_code_checker_pylint/test_reporting.py`,
  `tests/test_code_checker_pylint/test_reporting_budget.py`,
  `tests/test_checker_tools.py`, `tests/test_server_params.py`,
  `tests/test_toolkit_check.py`

## WHAT

```python
# reporting.py
def get_pylint_prompt(...same params...) -> tuple[str | None, str | None]
    # (prompt or None when no issues, pylint_results.workers_note)
```

## ALGORITHM

`get_pylint_prompt`: unchanged body; every `return X` becomes
`return X, pylint_results.workers_note` (error path, no-issues path, stats-only
path, detailed path). Update the docstring's Returns.

`pylint_tool.run_pylint_check`:

```
pylint_prompt, workers_note = get_pylint_prompt(...)
result = checker_tools._format_pylint_result(pylint_prompt)
if workers_note: result = f"{workers_note}\n\n{result}"
```

`toolkit_checks._run_pylint`:

```
action = _result_from_findings(...)          # unchanged arguments
if result.workers_note:
    action = replace(action, summary=f"{action.summary} {result.workers_note}")
return action
```

## HOW

- `replace` is already imported in `toolkit_checks.py` (`dataclasses.replace`).
- The note is one line, so the `check@*` summary stays one line; it is
  appended for ok, findings and error summaries alike. The early
  target-resolution error return of `_run_pylint` has no note.
- `_format_pylint_result` is unchanged.

## Tests

- `test_reporting.py` / `test_reporting_budget.py`: unpack the tuple
  (`prompt, _ = get_pylint_prompt(...)`); add one test that the second element
  is the mocked `PylintResult.workers_note`, on both an issues and a no-issues
  result, and on an error result.
- `test_checker_tools.py`, `test_server_params.py`: mocks of
  `pylint_tool.get_pylint_prompt` return `(None, None)` / `("some issues", None)`.
  Add to `test_checker_tools.py`:
  - `("PROMPT", "workers: 3 (config.toml)")` → reply
    `"workers: 3 (config.toml)\n\nPROMPT"`;
  - `(None, "NOTE")` → reply starts with `"NOTE\n\n"` followed by the
    no-issues text;
  - `(None, None)` → reply equals the no-issues text (unchanged).
- `test_toolkit_check.py`: with `toolkit_checks.get_pylint_results` patched to
  return `PylintResult(0, [], workers_note="workers: 4 (auto, Windows, CPU load 48 %)")`,
  the pylint summary part is
  `"pylint found no issues. workers: 4 (auto, Windows, CPU load 48 %)"`;
  a findings result appends the note after `pylint found N issue(s).`; an
  error result appends it after the error text; `workers_note=None` leaves
  the summary unchanged.

## DATA

`get_pylint_prompt` → `tuple[str | None, str | None]`.
