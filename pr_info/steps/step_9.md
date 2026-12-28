# Step 9 — Rope tools (`move_symbol`, `rename_symbol`, `move_module`)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_9.md` exactly.
> Write the tests first, then the code. One commit for this step.

## Goal

The rope child process returns a typed status instead of the parent matching
`"Error…"` texts. A refactoring that was not carried out (validation refused, rope
failed, file not found, `move_module` left the file in place, timeout) raises
`ToolFailure`; `move_symbol` finishes its clean-up first.

## WHERE

- Modified: `src/mcp_tools_py/refactoring/rope_tools.py`,
  `src/mcp_tools_py/refactoring/rope_cli.py`,
  `src/mcp_tools_py/refactoring/__init__.py` (docstrings only)
- New: `tests/test_is_error/test_refactoring_rows.py`,
  `tests/test_refactoring/test_rope_outcome.py` (`tests/test_refactoring/test_rope_tools.py`
  is close to the 750-line limit)

## WHAT

```python
# rope_tools.py
RopeStatus = Literal["done", "refused", "failed"]

class RopeOutcome(NamedTuple):
    """Result of one rope operation.

    `refused`: validation stopped it before any file changed.
    `failed`: rope raised or did not finish; files may have changed.
    """
    status: RopeStatus
    text: str

def _move_symbol_impl(...) -> RopeOutcome: ...
def _rename_symbol_impl(...) -> RopeOutcome: ...
def _move_module_impl(...) -> RopeOutcome: ...
def _run_rope_subprocess(operation: str, args_dict: dict[str, object], timeout: int = 120) -> RopeOutcome: ...

def move_symbol(...) -> str: ...     # raises ToolFailure unless done
def rename_symbol(...) -> str: ...   # raises ToolFailure unless done
def move_module(...) -> str: ...     # raises ToolFailure unless done
```

## HOW

- `_impl` statuses:
  - `refused`: duplicate names, symbol not found, name collision, untracked file
    (`move_module`), symbol not found (`rename_symbol`);
  - `failed`: every `except Exception` branch; `move_module` when the file was not moved
    (the current WARNING text, without "completed successfully");
  - `done`: the success and dry-run texts.
- `rope_cli.main`: prints `json.dumps({"status": outcome.status, "result": outcome.text})`;
  an unexpected exception keeps `{"error": "<Type>: <msg>"}` with exit 1.
- `_run_rope_subprocess`: timeout, execution error, non-zero exit, `{"error": …}`, and
  unreadable JSON → `RopeOutcome("failed", <current text>)`; otherwise
  `RopeOutcome(output["status"], output["result"])`. No `startswith("Error")` checks remain;
  drop `_MOVE_SUCCESS_PREFIX`.
- `move_symbol`: file not found → `raise ToolFailure(...)`. After the child:
  dry run → `_remove_new_paths(snapshot)`; then if not `done` raise. Non-dry-run, not
  `done`: run the existing `_split_moved` / `_remove_new_paths` clean-up, append the
  "Rope changes cannot be rolled back … Moved/Not moved … check `git diff`" block only
  when `status == "failed"`, then raise `ToolFailure(text)`.
- `rename_symbol`, `move_module`: file not found → raise; not `done` → raise
  `ToolFailure(outcome.text)`; `done` → return `outcome.text`.
- Tool functions in `refactoring/__init__.py` stay one-liners; update their
  `Returns:`/`Raises:` docstrings.

## ALGORITHM

```
move_symbol(...):
    if not source exists: raise ToolFailure(f"Error: file not found: {source_file}")
    snapshot = _missing_paths(...); outcome = _run_rope_subprocess("move_symbol", ...)
    if dry_run: _remove_new_paths(snapshot)
    elif outcome.status != "done": text = cleanup_and_report(outcome)   # rollback block only for "failed"
    if outcome.status != "done": raise ToolFailure(text or outcome.text)
    return outcome.text
```

## DATA

`RopeOutcome(status, text)`; child JSON `{"status": "...", "result": "..."}` or
`{"error": "..."}`.

## TESTS (write first)

- `tests/test_refactoring/test_rope_outcome.py` (new file): `_impl` functions return
  the right status for each case; `_run_rope_subprocess` maps timeout / exit 1 / bad
  JSON to `failed` (patched `execute_command`); `move_symbol` with a refused validation
  raises without the "cannot be rolled back" text and leaves no new files; with a
  `failed` outcome raises with it; `move_module` that leaves the file in place raises.
- `tests/test_refactoring/test_rope_tools.py`: only adjust existing asserts on returned
  error texts (→ `pytest.raises(ToolFailure)` / `RopeOutcome`); add no new tests there.
- `tests/test_refactoring/test_refactoring_tools.py`: old error texts →
  `pytest.raises(ToolFailure)`.
- `tests/test_is_error/test_refactoring_rows.py` (real rope child on a `tmp_path`
  package): move/rename success → false; dry run → false; unknown symbol → true;
  missing source file → true; name collision → true; `move_module` of an untracked file
  inside a git repo → true (skip when git is missing).
- Slow or integration tests: `tests/test_refactoring/test_integration.py` (adjust error
  asserts if any).
