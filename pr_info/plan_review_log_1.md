# review-plan review log 1

## Round 1 — 2026-12-27

**Findings**:

Review done: two medium findings, nothing critical or high. The plan covers every requirement in the issue, and its claim that no source or test file imports `mcp_coder` holds.

pr_info/steps/summary.md:53 — medium — "After the steps" says what to do when unit tests fail on 3.14, but not when they fail on Windows. Windows failures are the likely ones (real paths, CRLF checkout, process handling). Add a line: fix in `src`/`tests` in this PR, or skip with a reason and open a follow-up issue.
pr_info/steps/summary.md:54 — medium — The 3.13 fallback renames only the matrix row. The `ci.yml` header comment and job comment (step_2.md:23, step_2.md:54) and both doc lines (step_2.md:59, step_2.md:61) would still say 3.14. Add "and change 3.14 to 3.13 in the comments and docs" to the fallback.

**Decisions**:

tasks

- In pr_info/steps/summary.md, in the 'After the steps' section near line 53, add guidance for unit tests that fail on Windows: fix the cause in src/ or tests/ within this PR, or skip the test with a stated reason and open a follow-up issue.
- In pr_info/steps/summary.md near line 54, extend the 3.13 fallback instruction: besides renaming the matrix row, also change 3.14 to 3.13 in the ci.yml header comment and job comment (step_2.md:23, step_2.md:54) and in both doc lines (step_2.md:59, step_2.md:61).

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-27

**Findings**:

`pr_info/steps/summary.md:51` — low — The Windows-install fallback says to reuse the `unit-tests` install step as it is. That step includes the `LOWEST_DEPS` env and its `--resolution lowest-direct` branch, which can never run here because the new job is skipped when `lowest-deps` is true. The fallback should name only the `mapfile … | tr -d '\r'` line and the single `uv pip install --system "${SPECS[@]}" ".[dev]"` line, with `shell: bash`.

**Decisions**:

dismiss

**Changes**:

dismiss
