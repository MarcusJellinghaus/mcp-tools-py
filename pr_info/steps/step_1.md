# Step 1 — `quick` / `standard` run mypy + ruff; permissions derived from `_CHECK_DEPTHS`

See [summary.md](./summary.md) for the overall design. This step is one commit.

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`.
> Change the check depths so `quick` and `standard` run mypy and ruff, derive
> `llm_permissions["check"]` from `_CHECK_DEPTHS`, and adapt the existing tests
> exactly as described. Write/adjust the tests first, then the code. Do not touch
> `_run_ruff`'s command or return-code handling (that is step 2) and do not edit
> docs or `check_instructions` (step 3). Run the project's checks; all must pass.

## WHERE

- `src/mcp_tools_py/toolkit_checks.py`
- `src/mcp_tools_py/toolkit.py`
- `tests/test_toolkit.py`
- `tests/test_toolkit_check.py`
- `tests/test_toolkit_check_errors.py`
- `tests/test_toolkit_check_pylint.py`
- `tests/test_toolkit_check_mypy.py`
- `tests/test_code_checker_mypy/test_integration.py`

## Tests first

### `tests/test_toolkit.py`

- `_EXPECTED_PERMISSIONS["check"]`:
  - `"quick"` and `"standard"`: `["mcp__mcp-tools-py__run_mypy_check", "mcp__mcp-tools-py__run_ruff_check"]`
  - `"full"`: unchanged (keep it as a literal pin).
- New exact pin next to it, imported from `mcp_tools_py.toolkit_checks`:

```python
_EXPECTED_CHECK_DEPTHS = {
    "quick": ("mypy", "ruff"),
    "standard": ("mypy", "ruff"),
    "full": ("mypy", "pylint", "vulture", "lint-imports", "tach", "ruff", "bandit", "deptry"),
}

def test_check_depths_are_exact(self) -> None:  # in TestDescribe
    assert _CHECK_DEPTHS == _EXPECTED_CHECK_DEPTHS
```

### `tests/test_toolkit_check.py`

- `_write_check_project(project_dir, source)`: additionally write an empty
  `project_dir / "ruff.toml"` so real ruff never reads a parent or user config.
  If ruff rejects an empty `ruff.toml`, write `line-length = 88\n` into it
  instead.
- New module constant next to `_patch_full_depth_clean`:

```python
_FULL_CLEAN_SUFFIX = (
    "; vulture found no issues.; lint-imports found no issues.; "
    "tach found no issues.; ruff found no issues.; bandit found no issues.; "
    "deptry found no issues."
)
```

- Rename the module constant `_PYLINT_ISSUE_SRC` to `_UNUSED_IMPORT_SRC`
  (it now feeds a ruff `F401` test, not a pylint one) and update every use —
  its only use is `test_standard_merges_mypy_clean_ruff_issue` below. The
  `_concatenate` test uses `_BOTH_ISSUES_SRC`, whose name stays accurate.
- `test_standard_merges_mypy_clean_pylint_issue` → rename to
  `test_standard_merges_mypy_clean_ruff_issue`; assert `"F401 (1 finding)"` in
  `fix_text` (instead of `W0611`); keep `len(findings) == 1` and
  `"mod.py: 3 — "` in `fix_text`.
- `test_standard_both_tools_failing_concatenates_findings` → rename to
  `test_standard_mypy_and_ruff_findings_concatenate` (mypy's return type +
  ruff's `F401` → `len == 2`).
- `TestRunCheck.test_unavailable_tool_short_circuits_before_running_anything`
  (the `standard` one): make `ruff` the unavailable tool
  (`tool_name != "ruff"`) and replace the `get_pylint_results` stub with a
  `toolkit_checks.execute_command` stub that records `"ruff"`; still assert
  `status == "error"` and `calls == []`. The `full`-depth twin is unchanged.
- `test_quick_clean_project_is_ok`, `test_quick_type_error_is_findings`,
  `test_deptry_not_run_at_standard_depth`: no code change; they now run real
  ruff on a ruff-clean project.

### `tests/test_code_checker_mypy/test_integration.py`

- `test_toolkit_plugin_crash_after_reveal_type_is_not_ok` runs `check@quick`
  on `tmp_path`, so it now runs real ruff too. Isolate it: add
  `"ruff.toml": ""` to the files `_write_plugin_crash_project` writes, so ruff
  never reads a parent-directory or user config. Its assertions stay
  unchanged (mypy's crash keeps the merged status at `error`).

### `tests/test_toolkit_check_errors.py`

- `_record_timeouts(monkeypatch, depth)`: drop the `if depth == "full"` branch.

```text
fake mypy and pylint as today (they record kwargs["timeout_seconds"])
for tool in _CHECK_DEPTHS[depth]:
    if tool not in ("mypy", "pylint"):
        monkeypatch.setitem(_CHECK_RUNNERS, tool, fake_runner(tool))
monkeypatch ToolContext.is_tool_available -> always True
return recorded
```

- `test_default_is_600_for_mypy_and_pylint` (parametrized quick/standard/full):
  `recorded["mypy"] == [600]` at every depth; at `full`
  `recorded["pylint"] == [600]`; otherwise `"pylint" not in recorded` and
  `recorded["ruff"] == [DEFAULT_CHECK_TIMEOUT]`.
- `test_project_tool_timeout_wins`: run at `"full"` (`pylint-timeout = 45` →
  pylint `[45]`, mypy `[600]`).
- `test_project_check_timeout_wins`: stays at `"standard"`; assert
  `recorded["mypy"] == [30]` and `recorded["ruff"] == [30]`.
- `TestCheckErrorSummaries`: `test_pylint_timeout_names_the_setting`,
  `test_multi_line_error_is_one_named_line`,
  `test_error_already_naming_the_tool_is_unchanged` run at `depth="full"`, call
  `_patch_full_depth_clean(monkeypatch)` (import it and `_FULL_CLEAN_SUFFIX`
  from `tests.test_toolkit_check`), and expect
  `"mypy found no issues.; <pylint part>" + _FULL_CLEAN_SUFFIX` as the exact
  summary. `raw == "line one\nline two"` stays.

### `tests/test_toolkit_check_pylint.py`

- Import `_CLEAN_SRC`, `_write_check_project`, `_patch_full_depth_clean`,
  `_FULL_CLEAN_SUFFIX` from `tests.test_toolkit_check`; delete the local
  duplicates of `_CLEAN_SRC` and `_write_check_project`.
- `_pylint_summary_part`: call `_patch_full_depth_clean(monkeypatch)`, run
  `depth="full"`, then

```text
mypy_part = "mypy found no issues.; "
assert summary.startswith(mypy_part) and summary.endswith(_FULL_CLEAN_SUFFIX)
return summary.removeprefix(mypy_part).removesuffix(_FULL_CLEAN_SUFFIX)
```

  Update its docstring to `check@full`. Never split on `"; "` (pylint's own
  error part contains `"; "`). The test bodies stay unchanged.

### `tests/test_toolkit_check_mypy.py`

- Its `_run_check` helper runs `check@quick` and asserts exact mypy-only
  summaries. Add `monkeypatch.setitem(_CHECK_DEPTHS, "quick", ("mypy",))`
  (import `_CHECK_DEPTHS` from `mcp_tools_py.toolkit_checks`) and say in the
  docstring that it pins `quick` to mypy so the tests see mypy's result alone.

## Implementation

### `src/mcp_tools_py/toolkit_checks.py`

```python
_CHECK_DEPTHS: dict[str, tuple[str, ...]] = {
    "quick": ("mypy", "ruff"),
    "standard": ("mypy", "ruff"),
    "full": (... unchanged ...),
}

# mypy has no cache on a fresh checkout.
_LONG_CHECK_TIMEOUT = 600  # seconds; mypy at every check depth, pylint at full
```

`_LONG_CHECK_TOOLS` and `_run_check` stay unchanged.

### `src/mcp_tools_py/toolkit.py` — `PythonToolkit.describe()`

```python
"check": {
    depth: [f"mcp__mcp-tools-py__run_{tool.replace('-', '_')}_check" for tool in tools]
    for depth, tools in _CHECK_DEPTHS.items()
},
```

`_CHECK_DEPTHS` is already imported there. Keep `format` / `test` entries as
they are.

## DATA

- `_CHECK_DEPTHS`: `dict[str, tuple[str, ...]]` as above.
- `llm_permissions["check"]`: `dict[str, list[str]]`, keys `quick`,
  `standard`, `full`, values in `_CHECK_DEPTHS` order.

## Done when

- `check@quick` and `check@standard` run mypy then ruff; `check@full` unchanged.
- `describe()` returns the new `_EXPECTED_PERMISSIONS`; `_CHECK_DEPTHS` is pinned.
- Every test touched above passes, as do the project's checks.
