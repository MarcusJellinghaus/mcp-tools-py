# Step 4 — bandit, deptry, vulture and ruff check tools

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md` exactly.
> Write the tests first, then the code. One commit for this step.

## Goal

The four tools raise `ToolFailure` for every "could not run" case. Findings, bandit's
"files not scanned", and vulture's unparsable files stay normal replies.

## WHERE

- Modified: `src/mcp_tools_py/checker_tools/bandit_tool.py`, `deptry_tool.py`,
  `vulture_tool.py`, `ruff_check_tool.py`;
  `src/mcp_tools_py/code_checker_vulture/runners.py` (`VultureResult`, `run_vulture_check`);
  `src/mcp_tools_py/code_checker_ruff/runners.py` (`run_ruff_check_impl`);
  `tests/test_is_error/test_check_rows.py` (new rows)

## WHAT

```python
# code_checker_vulture/runners.py
class VultureResult(NamedTuple):
    error: str | None
    messages: list[VultureMessage]
    unparsed: list[str]
    timed_out: bool = False
    return_code: int = 0     # new: vulture's exit code (2 = invalid arguments)
```

`run_ruff_check_impl(...) -> str` keeps its signature; it raises `ToolFailure` instead
of returning its rejection, timeout, execution-error, `Ruff error:` (exit 2) and
parse-error texts.

## HOW

- All four tools: availability → `check_named_paths(project_dir, target_directories,
  "target_directories", folders_only=<True for deptry only>)` → resolve → run.
  Early `return <text>` → `raise ToolFailure(<text>)`.
- Each broad `except Exception as e` gets `except ToolFailure: raise` first, and its
  `return error_msg` becomes `raise ToolFailure(error_msg) from e` (same text, same log).
- bandit: `if result.error is not None: raise ToolFailure(f"bandit error: {result.error}")`
  (`is not None`, so an empty error text is not read as "no issues").
- deptry: `if result.error is not None: raise ToolFailure(f"deptry error: {result.error}")`.
- vulture: `run_vulture_check` fills `return_code=result.return_code`. Tool:
  `if result.error is not None or result.return_code == 2: raise ToolFailure(output)`
  where `output = format_vulture_report(result, max_issues=max_issues)` (built first, so
  the message contains vulture's own lines). Exit 1 (unparsable file) and 3 (dead code)
  stay normal replies; missing paths were already refused.
- ruff check: raises inside `run_ruff_check_impl` (tool-only helper).
- Docstrings: `Returns:` without "or an error message string"; add `Raises: ToolFailure`.
- The toolkit uses `run_bandit_check_impl`, `run_deptry_check_impl`,
  `run_vulture_check`, `build_ruff_command` and `parse_ruff_json_output`: they must not
  raise; the new `VultureResult.return_code` is ignored there.

## ALGORITHM

```
tool(...):
    if not available: raise ToolFailure(unavailable_message)
    check_named_paths(project_dir, target_directories, "target_directories", folders_only=deptry)
    resolved = resolve_...(); if isinstance(resolved, str): raise ToolFailure(resolved)
    result = run(...)
    if <tool-specific failure>: raise ToolFailure(<current text>)
    return report
```

## DATA

`VultureResult.return_code: int = 0`.

## TESTS (write first)

- `tests/test_is_error/test_check_rows.py`, new rows (real tools on a `tmp_path` project
  unless noted):
  - bandit with `target_directories=["missing"]` → true; `[]` → true; a file with
    `assert` → false; a file with a syntax error ("files not scanned") → false;
    runner patched to return `BanditResult(..., error="")` → true;
  - deptry with a file path in `target_directories` → true; runner patched to time out → true;
  - vulture on dead code → false; on a file with a syntax error → false;
    `extra_args=["--no-such-option"]` → true;
  - ruff check on a finding → false; `extra_args=["--statistics"]` → true;
    `extra_args=["--no-such-option"]` → true; `target_directories=["missing"]` → true.
- Existing tests asserting the old texts: `tests/test_code_checker_bandit/`,
  `tests/test_code_checker_deptry/` (create the folders the fixtures name),
  `tests/test_code_checker_vulture/`, `tests/test_code_checker_ruff/`,
  `tests/test_checker_tools.py`, `tests/test_tool_availability/`,
  `tests/test_server_params.py` → `pytest.raises(ToolFailure)` / `ToolError`.
- Toolkit tests (`tests/test_toolkit_check*.py`) must pass unchanged.
- Slow or integration tests: none.
