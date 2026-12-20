# Step 3 — `verify` reports invalid values and unregistered names

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_3.md`).
Steps 1–2 are done. Write the tests first, then the code, until the project's checks
pass. One commit.

## WHERE

- `src/mcp_tools_py/toolkit.py` — `PythonToolkit.verify`, `_marker_group_items`.
- `tests/test_toolkit_verify.py` — `TestVerifyMarkerGroups` (extend `_verify` with a `config` argument) or a new small class next to it.

## WHAT

```python
def _marker_group_items(
    context: ToolContext, excluded: list[str], check_registered: bool
) -> list[VerifyItem]
```

## HOW

- `verify`:
  - `excluded = resolve_excluded_markers(self.config, UNATTENDED_EXCLUDED_MARKERS)` once.
  - `isinstance(excluded, str)` and `action in (None, "test")` →
    `VerifyItem(name=EXTERNAL_MARKERS_KEY, status="error", message=excluded)`.
  - `action == "test"` and the value is valid →
    `_marker_group_items(context, excluded, EXTERNAL_MARKERS_KEY in self.config)`;
    invalid → no marker-group items.
  - Append the config item to the returned list, before the marker items.
- `_marker_group_items`:
  - Replace `UNATTENDED_EXCLUDED_MARKERS` with `excluded` (both uses).
  - After the registered names are read successfully, build the unregistered warning
    (only when `check_registered`), and include it in every later return
    (also the "no integration group" and failed-collection returns).
  - The default list is never checked: projects that don't set the key must stay clean.
- Update both docstrings (`verify` lists the new `external-markers` item).
- Import `EXTERNAL_MARKERS_KEY` from `mcp_tools_py.toolkit_pytest`.

## ALGORITHM

```
unregistered = [m.removeprefix("not ") for m in excluded if m.removeprefix("not ") not in names]
warning = [VerifyItem(name=EXTERNAL_MARKERS_KEY, status="warning",
           message=f"not registered pytest markers: {', '.join(unregistered)} - check for a typo")]
          if check_registered and unregistered else []
... existing group logic, every return prefixed with `warning +`
```

## DATA

`list[VerifyItem]`; new item name `external-markers`, status `error` (invalid value) or
`warning` (unregistered names). The two never occur together.

## Tests (write first)

In `tests/test_toolkit_verify.py` (pass `config` to `PythonToolkit(config)` via the helper):

- Invalid value, `action="test"` and `action=None` → exactly one `external-markers` item,
  status `error`, message contains `"external-markers"`; for `"test"`, no `marker:` items
  and `collect_marks` not called.
- `{"external-markers": ["mssql_integration", "integration"]}` with registered `["integration"]`
  → one `external-markers` warning naming `mssql_integration`, not `integration`.
- Same config with both registered → no `external-markers` item.
- No config with registered `["integration"]` → no `external-markers` item
  (default list is not checked).
- Override changes the empty-group diagnosis: config `["slow"]`, registered `["integration", "slow"]`,
  marks with both carriers carrying `integration` and `slow` → `marker:integration` warning equals
  `diagnose_group("integration", [], ["not slow"], marks)`.
- `action="format"` with an invalid value → no `external-markers` item.
