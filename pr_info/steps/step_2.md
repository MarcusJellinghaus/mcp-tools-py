# Step 2 — `_run_ruff` never writes files; ruff exit code 2 is `error`

See [summary.md](./summary.md) for the overall design. This step is one commit.
It builds on step 1 (ruff already runs at `check@quick`).

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`.
> Make `_build_ruff_command` public as `build_ruff_command` (use the rename
> refactoring tool so every reference follows), write the new tests in
> `tests/test_toolkit_check_ruff.py` first, then change
> `toolkit_checks._run_ruff` to use `build_ruff_command` and to report ruff's
> exit code 2 as an error. Keep calling `execute_command` and
> `parse_ruff_json_output` through the `toolkit_checks` namespace. Run the
> project's checks; all must pass.

## WHERE

- `src/mcp_tools_py/code_checker_ruff/runners.py` — rename only.
- `tests/test_code_checker_ruff/test_runners.py` — follows the rename.
- `src/mcp_tools_py/toolkit_checks.py` — `_run_ruff`.
- `tests/test_toolkit_check_ruff.py` — new.

## WHAT

- `code_checker_ruff.runners.build_ruff_command(ruff_binary: str, target_directories: list[str], select: list[str] | None = None, extra_args: list[str] | None = None, output_format: str = "json", fix: bool = False) -> list[str]`
  — same body as today's `_build_ruff_command`, only the name changes.
- `toolkit_checks._run_ruff(context: ToolContext, depth: str) -> ActionResult`
  — same signature.

## HOW

- In `toolkit_checks.py`:
  `from mcp_tools_py.code_checker_ruff.runners import build_ruff_command`.
  `toolkit_checks` already imports other `code_checker_*` runners; no
  import-linter or tach change is needed.
- `_run_ruff` keeps calling `execute_command(...)` and
  `parse_ruff_json_output(...)` as module globals of `toolkit_checks`
  (existing monkeypatch seams).
- No extra one-line handling: `_run_check` already wraps every result in
  `_name_error`, which collapses the summary (ruff's stderr starts with
  "ruff failed", so no "ruff: " prefix is added) and moves a multi-line
  summary into `raw`.

## ALGORITHM (`_run_ruff`)

```text
dirs = resolve_target_directories(...); error if str          # unchanged
binary = context.tool_environment.binary("ruff"); error if None  # unchanged
result = execute_command(build_ruff_command(str(binary), dirs), cwd=..., timeout_seconds=...)
timed_out -> _timed_out(...); execution_error -> "ruff failed to run: ..."  # unchanged
if result.return_code == 2:
    return ActionResult(status="error", summary=result.stderr.strip() or "ruff exited with code 2")
parse JSON and map findings                                     # unchanged
```

Update the docstring's Returns: "error" also when ruff exits with code 2
(summary: its stderr, or "ruff exited with code 2"); the command never
writes files (`--no-fix --no-fix-only`).

## Tests first — `tests/test_toolkit_check_ruff.py`

Module docstring: tests for how PythonToolkit's `check` action runs ruff.

Helper:

```python
def _run_quick(tmp_path, monkeypatch, command_result) -> tuple[ActionResult, list[list[str]]]:
    """Run check@quick with mypy clean and ruff's subprocess faked.

    Returns: the ActionResult and the commands passed to execute_command.
    """
    _write_check_project(tmp_path, _CLEAN_SRC)          # from tests.test_toolkit_check
    fake run_mypy_check -> MypyResult(return_code=0, messages=[])
    fake toolkit_checks.execute_command -> record command, return command_result
    return PythonToolkit().run(ActionRequest("check", "quick", tmp_path, {})), commands
```

Tests:

1. `test_command_never_fixes` — `make_command_result(0, stdout="[]")`;
   the single recorded command contains `"--no-fix"` and `"--no-fix-only"`,
   both before the target directory (`command[-1] == "src"`); status `ok`.
2. `test_exit_code_2_is_error` — parametrized:
   - stderr `"ruff failed\n  Cause: Failed to parse ruff.toml\n"` →
     summary `"mypy found no issues.; ruff failed Cause: Failed to parse ruff.toml"`,
     `raw == "ruff failed\n  Cause: Failed to parse ruff.toml"`.
   - stderr `""` → summary `"mypy found no issues.; ruff exited with code 2"`
     (the fallback already starts with "ruff", so `_named` adds no prefix),
     `raw == ""`.
   For both: `status == "error"`, `"\n" not in summary`, `findings == []`.
   Use `make_command_result(return_code=2, stdout="", stderr=...)`.

## DATA

- Exit 2: `ActionResult(status="error", summary=<one line>, raw=<multi-line stderr or "">, findings=[])` after `_name_error`.
- Command: `[<ruff>, "check", "--output-format", "json", "--no-fix", "--no-fix-only", *dirs]`.

## Done when

- `_run_ruff`'s command always carries `--no-fix --no-fix-only`.
- A ruff exit code 2 yields `error` with a one-line summary naming ruff.
- The new tests and the existing ruff/toolkit tests pass, as do the project's checks.
