# Step 3 — ruff ignore clean-up

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md`.
> Edit only the ruff ignore settings in `pyproject.toml`. This step is one commit.
> Step 1 must be done first.

## Precondition

After the edit, ruff reports no `S603` or `S607` finding in `src/`. If it does,
write one line to `pr_info/.blocked.txt` naming the file and rule, and stop.

## WHERE

`pyproject.toml`: `[tool.ruff.lint] ignore` and `[tool.ruff.lint.per-file-ignores]`

## WHAT

1. Global `ignore`: remove the `"S404"` and `"S603"` lines, with their comments.
2. `"tests/**/*.py"`: add `"S603"` to the list. Extend the comment above it with
   one short clause, e.g. "S603 on subprocess calls with internally built argv".
3. `"tools/**"`: add `"S603"` to the list (`= ["DOC201", "S603"]`).
4. Remove the line `"src/mcp_tools_py/refactoring/rope_tools.py" = ["S607"]`.
5. Keep `"tests/test_refactoring/test_integration.py" = ["S607"]`. Its comment
   currently reads "These call git by name on purpose". Change it to the singular,
   "This calls git by name on purpose (resolved via PATH)."

## HOW

Configuration only; no code changes.

## ALGORITHM

None.

## DATA

None.

## TESTS

- No test changes. The ruff check after the edit is the verification: there must
  be no new findings in `src/`, `tests/` or `tools/`.
- Slow or integration tests: none.
