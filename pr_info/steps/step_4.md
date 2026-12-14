# Step 4 — `pylint_workers` verify item

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step
> (`pr_info/steps/step_4.md`) only. Add a `pylint_workers` item to
> `PythonToolkit.verify()` for `action` `None` and `"check"`, using
> `workers_verify("pylint_workers")` from `utils/cpu_workers.py`. Tests first,
> then the code. One commit.

## WHERE

- `src/mcp_tools_py/toolkit.py` (`verify`)
- `tests/test_toolkit_verify.py`

## WHAT / HOW

In `verify`, next to `distribution_items`:

```python
workers_items = (
    [VerifyItem("pylint_workers", *workers_verify("pylint_workers"))]
    if action in (None, "check")
    else []
)
```

and add `+ workers_items` to the returned list (after the tool items).
`workers_verify` is already imported in step 1. It reads `config.toml` only;
it never samples the CPU.

## Tests (first)

- `TestVerify.test_healthy_environment_is_all_ok`: 16 items, names include
  `"pylint_workers"`.
- `TestVerifyAction.test_check_reports_every_full_tool`: expected set adds
  `"pylint_workers"`.
- New: `"test"` and `"format"` actions omit `pylint_workers`.
- New `TestVerifyPylintWorkers` (parametrised over action `None` / `"check"`):
  - no config → `("ok", "auto (default)", None)`;
  - `pylint_workers = 2` → `ok`, `"2 (config.toml)"`;
  - `pylint_workers = "x"` → `warning`, hint is `VALID_VALUES_HINT`.

## DATA

`VerifyItem(name="pylint_workers", status, message, hint)` — same shape as
the `pytest_workers` item.
