# review-implementation review log 1

## Round 1 — 2026-12-14

**Findings**:

`src/mcp_tools_py/code_checker_lint_imports/runners.py:376` — low — The `check@*` summary for an unparseable lint-imports run reads only `lint-imports: ERROR: lint-imports output could not be parsed`. lint-imports' own output, which says why it failed, now appears only in `raw`, and mcp-coder never reads `raw`. The pytest and marker-read paths keep the last stderr line in the summary (decision 21). `_run_lint_imports` at `src/mcp_tools_py/toolkit_checks.py:461` could keep the last output line the same way.
`src/mcp_tools_py/toolkit_checks.py:458` — low — The second `state` lookup is redundant, and its comment is misleading. `header` already skips `[Info:` lines, so it is already the `===` state line. Use `header` directly.
`src/mcp_tools_py/toolkit_checks.py:461` — low — The lint-imports error summary names the tool twice: `lint-imports: ERROR: lint-imports failed to run: …`. The cause is that `_named` only checks the start of the text, which begins with `ERROR:`. This goes against decision 1 ("prefix unless it already names the tool").
`src/mcp_tools_py/toolkit_checks.py:193` — low — The `--check-timeout N s` branch in `timeout_text` never runs in the toolkit path: `_build_context` always sets `check_timeout=None`, which the issue states. Yet `docs/pyproject-configuration.md:33` documents the label as if a user can see it. Drop the sentence from the docs, or drop the branch and its doc (YAGNI).

**Decisions**:

tasks

- In `_run_lint_imports` (src/mcp_tools_py/toolkit_checks.py, around line 461) and the unparseable-output path in src/mcp_tools_py/code_checker_lint_imports/runners.py:376, add the last non-empty line of lint-imports' own output to the `check@*` error summary, the same way the pytest and marker-read paths add the last stderr line (decision 21). Add or extend a unit test that asserts the summary contains that line.
- Fix the duplicated tool name in the lint-imports error summary (src/mcp_tools_py/toolkit_checks.py:461). The summary currently reads `lint-imports: ERROR: lint-imports failed to run: …`. Either make `_named` see that the text already names the tool even when it starts with `ERROR:`, or build the message so the tool is named only once. This applies decision 1. Add a test that asserts `lint-imports` appears exactly once in the summary.
- In src/mcp_tools_py/toolkit_checks.py:458, delete the redundant second `state` lookup and its misleading comment. Use `header` directly, since it already skips `[Info:` lines and is the `===` state line.
- Remove the `--check-timeout N s` branch from `timeout_text` (src/mcp_tools_py/toolkit_checks.py:193). It can never run because `_build_context` always sets `check_timeout=None`. Also remove the matching sentence in docs/pyproject-configuration.md:33, and update any tests that cover only that branch.

**Changes**:

applied
applied
applied
applied
applied

## Round 2 — 2026-12-14

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

rebase-needed

**Escalate reason**: rebase
