# Step 3: wire the item into `PythonToolkit.verify`

Read [summary.md](summary.md) first. Steps 1 and 2 (`utils/python_layout.py`)
are done.

## LLM prompt

> Implement step 3 of `pr_info/steps/summary.md` as described in
> `pr_info/steps/step_3.md`. Update the tests first, then the code. Keep it
> minimal; one commit for this step.

## WHERE

- `src/mcp_tools_py/toolkit.py` — `PythonToolkit.verify` and its docstring.
- `tests/test_toolkit_verify.py` — two existing tests, one new test.

## WHAT

No new functions. In `verify`:

```python
layout_items = (
    [VerifyItem(LAYOUT_ITEM, *layout_verify(project_dir))]
    if action in (None, "check")
    else []
)
```

appended to the returned list after `workers_items`.

## HOW

- Import: `from mcp_tools_py.utils.python_layout import LAYOUT_ITEM, layout_verify`.
- Docstring of `verify`: for None and "check", one `target directories` item —
  the folders the checks cover (ruff's list, script folders included) and the
  Python files outside them; `ok`, `warning` when no configured source folder
  exists but Python files are outside, `error` when no folder resolves. Never
  for "format" or "test".
- Keep `toolkit.py` at or under 750 lines.

## ALGORITHM

none (one conditional list, as for `workers_items`).

## DATA

One `VerifyItem(name="target directories", status, message, hint)`.

## TESTS

`tests/test_toolkit_verify.py`:

- `test_healthy_environment_is_all_ok`: also create `tmp_path / "src"` and
  `tmp_path / "tests"`; expect 17 items, all `ok`; add `"target directories"`
  to the name set.
- `test_check_reports_every_full_tool`: add `"target directories"` to the set.
- New `test_format_and_test_omit_target_directories`, parametrized over
  `"format"` and `"test"` (patch `_GET_ENVIRONMENT_INFO` with `_BOTH` as the
  neighbouring tests do) → no item named `"target directories"`.

Slow or integration tests: none.
