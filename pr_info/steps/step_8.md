# Step 8 — `run_ruff_fix`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_8.md` exactly.
> Write the tests first, then the code. One commit for this step.

## Goal

`run_ruff_fix` raises `ToolFailure` when ruff could not run, and when fixes were only
partly done; the message then says which files fixes were applied to. Fixes with
remaining findings, "No fixable violations found", and an unparsable file skipped
beside fixed ones stay normal replies.

## WHERE

- Modified: `src/mcp_tools_py/code_checker_ruff/runners.py` (`run_ruff_fix_impl`),
  `src/mcp_tools_py/checker_tools/ruff_fix_tool.py`,
  `tests/test_is_error/test_formatter_rows.py` (new rows)

## WHAT

`run_ruff_fix_impl(...) -> str` keeps its signature (tool-only helper) and raises
`ToolFailure`:

- before any change: `--statistics` rejection, pre-check timeout, execution error,
  exit 2, parse error → current texts;
- after `--fix` ran: fix timeout, execution error, exit 2, unparsable JSON → current
  text plus `"Fixes may have been applied to: <changed_files>"` (the pre-check list).

## HOW

- `ruff_fix_tool.py`: availability → `check_named_paths(project_dir,
  target_directories, "target_directories")` → resolve → run; early returns raise;
  broad except gets `except ToolFailure: raise` first and raises
  `ToolFailure(error_msg) from e`.
- A file with a syntax error arrives as an `invalid-syntax` diagnostic with exit 1: it
  stays in the normal fix report.
- Docstring: `Returns:` fix report; `Raises: ToolFailure`.

## ALGORITHM

```
applied = f"Fixes may have been applied to: {', '.join(changed_files)}"
if fix_result.timed_out:      raise ToolFailure(f"Ruff fix timed out after {t} seconds.\n{applied}")
if fix_result.execution_error: raise ToolFailure(f"Ruff fix execution error: {...}\n{applied}")
if fix_result.return_code == 2: raise ToolFailure(f"Ruff fix error: {stderr}\n{applied}")
if parse_error: raise ToolFailure(f"Ruff applied fixes but could not parse remaining issues: ...\n{applied}")
```

## DATA

No new types.

## TESTS (write first)

- `tests/test_code_checker_ruff/`: each failure path of `run_ruff_fix_impl` raises
  `ToolFailure` (patched `execute_command`); the post-fix ones name the changed files;
  "No fixable violations" and the normal report are returned.
- `tests/test_is_error/test_formatter_rows.py`: ruff fix on a fixable file → false;
  on a fixable file beside a file with a syntax error → false;
  `extra_args=["--statistics"]` → true; `target_directories=["missing"]` → true;
  fix run patched to time out after a successful pre-check → true, text names the file.
- `tests/test_checker_tools.py` (ruff fix parts): old error texts →
  `pytest.raises(ToolFailure)` / `ToolError`.
- Slow or integration tests: none.
