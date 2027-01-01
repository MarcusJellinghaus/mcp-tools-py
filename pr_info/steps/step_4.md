# Step 4: Documentation corrections

See [summary.md](./summary.md). Two small text fixes, one commit.

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_4.md` and implement
> step 4 only. Change text only. Run the project's checks. Do not edit
> `pr_info/TASK_TRACKER.md` beyond ticking your own tasks.

## WHERE / WHAT

1. `src/mcp_tools_py/checker_tools/lint_imports_tool.py`,
   `run_lint_imports_check(extra_args: list[str] | None = None) -> str`: the
   docstring suggests `["--verbose"]`, which the tool removes from `extra_args`.
   Drop that example and state that `--verbose`/`-v` are removed.
2. `docs/pyproject-configuration.md`, section "Per-call overrides": replace the
   paragraph with:
   - `run_mypy_check`, `run_pytest_check` and `run_deptry_check` accept
     `timeout_seconds`, which outranks everything above.
   - `move_symbol` accepts it too; it only overrides the server's
     `--refactoring-timeout`, and no `[tool.mcp-tools-py]` key applies.
   - The other tools do not accept it.

## HOW / ALGORITHM / DATA

Docstring and Markdown only. No code changes.

## TESTS

None to write. Slow/integration: none.
