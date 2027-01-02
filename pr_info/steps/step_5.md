# Step 5: split `_move_symbol_impl`

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_5.md`. Implement step 5 only. Behaviour and every output text stay exactly as they are.

## WHERE

`src/mcp_tools_py/refactoring/move_symbol.py`. This is a hand edit: move the existing statements into the new functions, unchanged.

## WHAT

```python
def _check_move_request(
    project_dir: Path, source_file: str, symbol_names: list[str], dest_file: str
) -> RopeOutcome | None

def _dry_run_text(
    project_dir: Path, source_file: str, symbol_names: list[str],
    moved_names: list[str], all_change_lines: list[str], diffs: list[str],
) -> str

def _result_text(
    project_dir: Path, source_file: str, dest_file: str, symbol_names: list[str],
    moved_names: list[str], all_change_lines: list[str], removed_imports: list[str],
) -> str
```

## HOW

- `_check_move_request` returns a `refused` outcome or `None`. It does not raise and creates no files. Check order: duplicates, missing symbols, name collisions.
- It is called **outside** the `try`, before anything is created.
- Both text builders are called **inside** the `try`: an exception there keeps the "Error moving symbol:" text.
- `_remove_self_imports` stays in `_move_symbol_impl`, before `_result_text`.
- Keep both destination-creating branches (`dry_run` and not); they look alike but differ.
- Give each new function a docstring with a `Returns:` section.

## ALGORITHM (`_move_symbol_impl`)

```
refused = _check_move_request(...); if refused: return refused
create destination (both existing branches)
try:
    move each symbol in reverse order          # unchanged
    if dry_run: return done(_dry_run_text(...))
    removed = _remove_self_imports(...); return done(_result_text(...))
except Exception: return failed(...)           # unchanged
```

## DATA

`_check_move_request` → `RopeOutcome("refused", text)` or `None`. Builders → the report string that becomes the `done` outcome's text.

## TESTS

- `tests/test_refactoring/test_move_symbol.py` (unchanged; it covers all three refusals, the preview, the result and the rope error).
- Slow/integration: `tests/test_refactoring/test_integration.py`.
- Issue check: `_move_symbol_impl` had complexity 18. Run ruff with `select=["C901"]` on `src/mcp_tools_py/refactoring` and confirm it is no longer reported.
