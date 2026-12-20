# Step 1 — Resolver + `test@unattended` uses the effective list

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`).
Write the tests first, then the code, until the project's checks pass. One commit.

## WHERE

- `src/mcp_tools_py/toolkit_pytest.py` — new function `resolve_excluded_markers`, placed just above `unattended_groups`.
- `src/mcp_tools_py/toolkit.py` — `PythonToolkit.run`, `_run_test`.
- `tests/test_toolkit_unattended.py` — new class `TestResolveExcludedMarkers`; new tests in `TestRunUnattended`.

## WHAT

```python
# toolkit_pytest.py
EXTERNAL_MARKERS_KEY = "external-markers"

def resolve_excluded_markers(
    config: Mapping[str, Any], default: list[str]
) -> list[str] | str:
    """The `test@unattended` exclusion filter entries, from the toolkit config.

    Returns:
        A copy of `default` when the key is unset; `["not <name>", ...]` for a
        valid value (`[]` excludes nothing); otherwise one error message naming
        `[tool.mcp-coder.toolkit.mcp-tools-py] external-markers`.
    """

# toolkit.py
def _run_test(context: ToolContext, depth: str, excluded: list[str] | str) -> ActionResult
```

## HOW

- `toolkit_pytest.py`: `import keyword`, `from collections.abc import Mapping`.
- `toolkit.py`: import `resolve_excluded_markers` from `mcp_tools_py.toolkit_pytest` (existing import block).
- `PythonToolkit.run`, test branch:
  `return _run_test(context, request.depth, resolve_excluded_markers(self.config, UNATTENDED_EXCLUDED_MARKERS))`.
- `_run_test`, at the start of the `unattended` branch (before `_registered_markers`):
  an `str` → `return ActionResult(status="error", summary=excluded)`; otherwise use
  `excluded` in place of `UNATTENDED_EXCLUDED_MARKERS` in `unattended_groups(...)` and
  `run_unattended(...)`. Other depths ignore `excluded`. Add the parameter to the docstring.
- Update the `diagnose_group` docstring: `excluded` is the effective list from
  `resolve_excluded_markers`, no longer "(UNATTENDED_EXCLUDED_MARKERS)".
- Module docstring of `toolkit_pytest.py`: mention it also resolves the excluded markers.

## ALGORITHM

```
if EXTERNAL_MARKERS_KEY not in config: return list(default)
value = config[EXTERNAL_MARKERS_KEY]
if not isinstance(value, list) or not all(
        isinstance(e, str) and e.isidentifier() and not keyword.iskeyword(e) for e in value):
    return f"[tool.mcp-coder.toolkit.mcp-tools-py] {EXTERNAL_MARKERS_KEY}: {value!r} is not a list of plain marker names"
return [f"not {name}" for name in value]
```

## DATA

- Valid: `list[str]` of `"not <name>"` entries — the form `unattended_groups`, `run_unattended`
  and `diagnose_group` already take.
- Invalid: `str` error message (one line).

## Tests (write first)

`TestResolveExcludedMarkers` in `tests/test_toolkit_unattended.py`:

- `{}` → equals `UNATTENDED_EXCLUDED_MARKERS` and is not the same object.
- `{"external-markers": ["mssql_integration"]}` → `["not mssql_integration"]`.
- `{"external-markers": []}` → `[]`.
- Parametrised invalid values → `str` containing `"external-markers"`:
  `"mssql_integration"` (not a list), `[1]`, `[""]`, `["a or b"]`, `["not x"]`, `["and"]`.

`TestRunUnattended` — extend the `_run` helper with `config: dict[str, Any] | None = None`,
passed as `PythonToolkit(config)`:

- Override `["mssql_integration"]` with registered `["integration"]`: every group's
  `markers` kwarg contains `"not mssql_integration"` and none of the default entries.
- `[]` with registered `["integration"]`: unit group markers `== ["not integration"]`.
- Invalid value: status `"error"`, summary contains `"external-markers"`, pytest mock not called.
