# Step 2: rename symbol

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_2.md`. Implement step 2 only, following the rules and the "After each move" list in the summary.

## WHERE / WHAT

**Source move:** `refactoring/rope_tools.py` → `refactoring/rename_symbol.py` (new):
`_rename_symbol_impl`, `rename_symbol`.

```python
def _rename_symbol_impl(project_dir: Path, file_path: str, symbol_name: str, new_name: str, dry_run: bool) -> RopeOutcome
def rename_symbol(project_dir: Path, file_path: str, symbol_name: str, new_name: str, dry_run: bool = False, timeout: int = 120) -> str
```

**Test move:** → `tests/test_refactoring/test_rename_symbol.py` (new):

- from `test_rope_tools.py`: `test_rename_symbol`, `test_rename_updates_references`, `test_rename_dry_run`, `test_rename_not_found`, `test_rope_does_not_create_ropeproject_folder`
- from `test_rope_outcome.py`: `test_rename_symbol_impl_statuses`, `test_rename_symbol_refused_raises`

## HOW

Import `rename_symbol` / `_rename_symbol_impl` from `mcp_tools_py.refactoring.rename_symbol` in:
`refactoring/__init__.py` (keeps the alias `rope_rename_symbol`), `rope_cli.py`, `test_integration.py`, `test_rope_outcome.py` (`test_missing_source_file_raises` still uses it) and `test_rename_symbol.py`.

`test_rope_tools.py`: remove its `rename_symbol` import from `rope_tools` once the function and its tests have moved.

The new module needs no logger.

## ALGORITHM / DATA

Unchanged.

## TESTS

- `tests/test_refactoring/` and `tests/test_main_args.py` (count check).
- Slow/integration: `tests/test_refactoring/test_integration.py`.
