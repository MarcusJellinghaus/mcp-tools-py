# Step 1: Toolkit tests build results with `make_pytest_results`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_1.md`). Change tests only — no file under `src/`.
Commit once when the changed tests pass.

## Why

The issue asks for this first: after it, step 4 changes the return type, its
callers and the helper in one commit, and the toolkit tests follow by changing
only `tests/_pytest_results.py` and the kwargs they pass.

## WHERE

- `tests/test_toolkit_test.py` — `_error_results`, `TestRunTestPathsNote.test_skipped`
  and any other literal result dict
- `tests/test_toolkit_test_errors.py` — `_timeout_results`,
  `test_skipped_is_one_line_with_details_in_raw`,
  `test_exception_error_names_last_stderr_line`, and any other literal dict
- `tests/test_toolkit_workers.py` — the helper building an ERROR result
- Any other `tests/test_toolkit*.py` that builds a `check_code_with_pytest`
  result as a dict literal (search for `"verdict": RunVerdict`)

`tests/_pytest_results.py` stays unchanged in this step.

## WHAT

Replace every dict literal of the form

```python
{"verdict": RunVerdict(RunStatus.ERROR, [...], code), "test_results": report, ...}
```

with

```python
make_pytest_results(
    RunStatus.ERROR,
    [...],
    verdict=RunVerdict(RunStatus.ERROR, [...], code),  # only when exit_code != 0
    test_results=report,
    ...,
)
```

`make_pytest_results(status, problems, **fields)` already merges `fields`
over `{"verdict": RunVerdict(status, problems, 0), "summary_text": ""}`, so the
resulting dicts are identical. Pass `verdict=` only where the exit code is not
0. Keep `{**helper(...), "test_paths_note": "NOTE"}` merges by passing the
note as a kwarg to the helper instead, where the helper is a
`make_pytest_results` call.

## ALGORITHM

None — mechanical rewrite; the assertions don't change.

## DATA

Unchanged: the helper still returns `dict[str, Any]`.

## Precondition

If a dict can't be expressed through `make_pytest_results` without a change
under `src/`, write one line to `pr_info/.blocked.txt` and stop.

## TESTS

- Change: the files listed under WHERE; assertions stay as they are.
- Slow or integration tests exercising this step: none.
