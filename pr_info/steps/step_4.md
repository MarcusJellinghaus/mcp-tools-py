# Step 4: move symbol, finish the split

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_4.md`. Implement step 4 only, following the rules and the "After each move" list in the summary. Do not split `_move_symbol_impl` yet.

## WHERE / WHAT

### Source move

`refactoring/rope_tools.py` → `refactoring/move_symbol.py` (new). **Use exactly this order** (the tool moves in reverse; other orders produce broken code):

`_CLEANUP_RETRIES`, `_CLEANUP_RETRY_DELAY`, `_ensure_parents`, `_module_dotted`, `_string_ref_lines`, `_read_symbols`, `_split_moved`, `_missing_paths`, `_retry_on_permission_error`, `_remove_new_paths`, `_remove_self_imports`, `_move_symbol_impl`, `move_symbol`

Then:
- Remove `_CLEANUP_RETRIES` and `_CLEANUP_RETRY_DELAY` from the new file's import from `rope_tools` (otherwise `ImportError`).
- Confirm `move_symbol._` does not occur in the new file.
- Give it its own `logger`.

```python
def _move_symbol_impl(project_dir: Path, source_file: str, symbol_names: list[str], dest_file: str, dry_run: bool) -> RopeOutcome
def move_symbol(project_dir: Path, source_file: str, symbol_names: list[str], dest_file: str, dry_run: bool = False, timeout: int = 120) -> str
```

### Test move → `tests/test_refactoring/test_move_symbol.py` (new)

Helpers first: `fake_execute_command`, `_create_sub_package` (from `test_rope_tools.py`), `_ROLLBACK` (from `test_rope_outcome.py`). Then:

- from `test_rope_tools.py`: every remaining `test_move_symbol*` test and `test_module_dotted`
- from `test_rope_outcome.py`: `test_move_symbol_impl_refuses_invalid_requests`, `test_move_symbol_impl_done`, `test_move_symbol_impl_rope_error_is_failed`, `test_move_symbol_refused_raises_without_rollback_text`, `test_move_symbol_failed_raises_with_rollback_text`, `test_move_symbol_failed_dry_run_raises`

### Rest of `test_rope_outcome.py`

Move `test_run_rope_subprocess_failures`, `test_run_rope_subprocess_passes_child_status` and `test_missing_source_file_raises` to `test_rope_tools.py`, then delete `test_rope_outcome.py`.

## HOW

- Import from `mcp_tools_py.refactoring.move_symbol` in `refactoring/__init__.py` (keeps the alias `rope_move_symbol`), `rope_cli.py`, `test_integration.py`, `test_move_symbol.py` and `test_rope_tools.py`.
- `test_move_symbol_attribute_error_hint` imports `_move_symbol_impl` inside its body: update it by hand.
- `execute_command` patches stay on `rope_tools`.
- `rope_tools.py`: drop imports nothing uses any more, and update the module docstring to say it holds the shared helpers of the three operation modules.
- `test_rope_tools.py`: update the module docstring to "shared helpers"; remove headings with nothing under them; in the `ropefolder=None and gitignore filtering` heading keep only the gitignore part.
- `.large-files-allowlist`: remove the `rope_tools.py` line and the comment above it, which then has nothing under it.

## ALGORITHM / DATA

Unchanged.

## TESTS

- `tests/test_refactoring/` and `tests/test_main_args.py` (count check).
- Slow/integration: `tests/test_refactoring/test_integration.py`.
- All changed or new files are within 750 lines.
