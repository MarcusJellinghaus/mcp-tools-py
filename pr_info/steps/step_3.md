# Step 3: move module

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_3.md`. Implement step 3 only, following the rules and the "After each move" list in the summary.

## WHERE / WHAT

**Source move:** `refactoring/rope_tools.py` → `refactoring/move_module.py` (new), `symbol_names` in this order:
`_cleanup_empty_dirs`, `_cleanup_package`, `_is_git_repo`, `_is_git_tracked`, `_move_module_impl`, `move_module`.

```python
def _move_module_impl(project_dir: Path, source_module: str, dest_package: str, dry_run: bool) -> RopeOutcome
def move_module(project_dir: Path, source_module: str, dest_package: str, dry_run: bool = False, timeout: int = 120) -> str
```

**Test move:** → `tests/test_refactoring/test_move_module.py` (new):

- from `test_rope_tools.py`: `test_move_module`, `test_move_module_dry_run`, `test_move_module_attribute_error_hint`, `test_git_helpers_when_git_check_fails`
- from `test_rope_outcome.py`: `test_move_module_impl_statuses`, `test_move_module_impl_untracked_file_is_refused`, `test_move_module_impl_file_left_in_place_is_failed`, `test_move_module_left_in_place_raises`

## HOW

- Import from `mcp_tools_py.refactoring.move_module` in `refactoring/__init__.py` (keeps the alias `rope_move_module`), `rope_cli.py`, `test_integration.py`, `test_rope_outcome.py` and `test_move_module.py`.
- `test_rope_tools.py`: remove its `move_module`, `_is_git_repo` and `_is_git_tracked` imports from `rope_tools` once the code and tests have moved.
- `test_move_module_attribute_error_hint` imports `_move_module_impl` inside its body: update it by hand.
- Patch targets:
  - `test_git_helpers_when_git_check_fails` → `mcp_tools_py.refactoring.move_module.execute_command`
  - `test_move_module_impl_untracked_file_is_refused` → `...move_module._is_git_repo` and `...move_module._is_git_tracked`
  - `test_move_module_left_in_place_raises` stays on `...rope_tools.execute_command`
- `move_module.py` gets its own `logger`.
- `docs/architecture/architecture.md`, "No git operations" bullet: `refactoring/rope_tools.py` → `refactoring/move_module.py`.

## ALGORITHM / DATA

Unchanged.

## TESTS

- `tests/test_refactoring/` and `tests/test_main_args.py` (count check).
- Slow/integration: `tests/test_refactoring/test_integration.py` (covers the real "not tracked by git" case).
