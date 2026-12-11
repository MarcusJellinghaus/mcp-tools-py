# Step 5 — `verify("test")`: empty marker groups as `warning` rows

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md`
> only. TDD: write the tests first, then change the code. Run mypy, ruff and
> the pytest file named below, then `run_format_code`, then commit this step
> as one commit.

## WHERE

- `src/mcp_tools_py/toolkit.py`: a new private helper, and one call from
  `PythonToolkit.verify`.
- `tests/test_toolkit_verify.py`.

## WHAT

```python
def _marker_group_items(context: ToolContext) -> list[VerifyItem]:
    """Report the `test@unattended` integration groups that select no tests.

    Returns:
        One "warning" item `marker:<name>` per empty group, carrying the
        `diagnose_group` message; one "warning" item `marker groups` when the
        markers can't be read or collected; nothing when pytest is unavailable,
        no integration group exists, or every group selects tests.
    """
```

Import `collect_marks` and `diagnose_group` from `mcp_tools_py.toolkit_pytest`
(the import block already exists).

In `verify`, append `_marker_group_items(context)` to the returned list **only
for `action == "test"`**. `verify(None)` is unchanged. Update the docstring's
`"test"` bullet.

## ALGORITHM

```
if not context.is_tool_available("pytest"): return []
names = _registered_markers(context);  if str -> [VerifyItem(name="marker groups", status="warning", message=names)]
integration = [n for n, _ in unattended_groups(names, UNATTENDED_EXCLUDED_MARKERS)[1:]]
if not integration: return []
marks = collect_marks(context, integration, _STRICT_MARKERS_OFF);  if str -> [VerifyItem("marker groups", "warning", marks)]
return [VerifyItem(name=f"marker:{n}", status="warning", message=msg)
        for i, n in enumerate(integration)
        if (msg := diagnose_group(n, integration[:i], UNATTENDED_EXCLUDED_MARKERS, marks))]
```

## DATA

`list[VerifyItem]` with `status="warning"` only. There are no rows on the
healthy path.

## Tests (write first), in `tests/test_toolkit_verify.py`

- Add a module-level autouse fixture that patches
  `"mcp_tools_py.toolkit._registered_markers"` to return `[]`, so existing
  `"test"` tests run no subprocess. Their expected name sets stay unchanged.

New `class TestVerifyMarkerGroups`, which patches `_registered_markers` and
`"mcp_tools_py.toolkit.collect_marks"`, with `_GET_ENVIRONMENT_INFO` → `_BOTH`:

1. Registered `["integration"]`, and both carriers also carry
   `claude_cli_integration` → one item `marker:integration`, status `warning`,
   with the same message as `diagnose_group`.
2. Registered `["integration"]`, and one selected test → no `marker:` item.
3. No integration marker registered → `collect_marks` is not called and there
   is no `marker` item.
4. `collect_marks` returns an error string → one `marker groups` warning
   carrying it.
5. `_registered_markers` returns an error string → one `marker groups` warning.
6. `verify(tmp_path)` (action None) → `_registered_markers` is not called.

## Checks

- `run_pytest_check(markers=["not integration"], extra_args=["tests/test_toolkit_verify.py"])`
- mypy and ruff.
