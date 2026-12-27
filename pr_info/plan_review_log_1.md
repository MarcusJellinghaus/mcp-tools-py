# review-plan review log 1

## Round 1 — 2026-12-27

**Findings**:

`pr_info/steps/step_1.md:40` — medium — The tail truncation is written inline as `"..." + detail[-MAX_STDERR_IN_ERROR:]`, which duplicates the existing `bound_text(..., keep="tail")` in `mcp_tools_py.utils.report_budget` (already used for error tails in `code_checker_pylint`'s sibling `code_checker_pytest/reporting.py`). Use `bound_text(detail, max_chars=MAX_STDERR_IN_ERROR, keep="tail")` and update the `...` assertion in the truncation row of the TESTS table (line 67) to match its marker.
`pr_info/steps/step_1.md:95` — low — The toolkit real-run test asserts that the summary "starts with `pylint`", but the success text "pylint found no issues." also starts with `pylint`. Assert that the summary contains `could not run`, so the test proves the new path ran and not some other error.
`pr_info/steps/summary.md:61` — medium — Step 2 only adds a few lines to `docs/upgrade-notes.md` and has no tests. The planning principles say to merge tiny steps, so fold the upgrade-notes entry into step 1's commit and delete `pr_info/steps/step_2.md`.

**Decisions**:

tasks

- In pr_info/steps/step_1.md (around line 40), replace the inline tail truncation `"..." + detail[-MAX_STDERR_IN_ERROR:]` with `bound_text(detail, max_chars=MAX_STDERR_IN_ERROR, keep="tail")` from `mcp_tools_py.utils.report_budget`, and update the truncation row of the TESTS table (around line 67) so its assertion expects bound_text's truncation marker instead of `...`.
- In pr_info/steps/step_1.md (around line 95), change the toolkit real-run test so it asserts the summary contains `could not run`, not just that it starts with `pylint`. The success text "pylint found no issues." also starts with `pylint`, so the current check can't show the new path ran.
- Fold step 2's docs/upgrade-notes.md entry into step 1: add the upgrade-notes change to step_1.md's file list and commit, delete pr_info/steps/step_2.md, and update pr_info/steps/summary.md (around line 61) so it lists one step only.

**Changes**:

applied
applied
applied
applied

## Round 2 — 2026-12-27

**Findings**:

`pr_info/steps/step_1.md:60` — medium — The limit `MAX_STDERR_IN_ERROR` is 500, the same as `bound_text`'s per-line cap (`LINE_CHARS`). Two consequences, worked out by reading the code, not by running it: (a) a stderr line longer than 500 characters keeps its start, not its end; (b) a last line longer than about 465 characters is dropped, so the error ends up as only `[... 1 lines / N chars omitted ...]` with no detail. Decision 3 (keep the end, the cause is in the last line) breaks for a long single-line stderr. Pass a `max_chars` that leaves room for at least one capped line plus the marker, or a plain tail slice. Add a TESTS row with one stderr line longer than 500 characters that asserts its last characters are kept.
`pr_info/steps/step_1.md:29` — medium — The plan moves `check_tool_missing_error` so it runs on every result, including valid JSON results. The check is a substring test for `No module named pylint`, so a stderr that mentions `No module named pylint_django` or similar would replace real findings with "pylint is not installed". This goes against Decision 1 (a valid JSON array without bit 32 is a result), and the issue only asks for the check in the could-not-run path. Run it inside the could-not-run block and the `execution_error` branch instead; the `No module named pylint` TESTS row still passes.

**Decisions**:

tasks

- In pr_info/steps/step_1.md (around line 60), go back to a plain tail slice of stderr, keeping the last MAX_STDERR_IN_ERROR characters behind a short truncation marker, instead of `bound_text`. bound_text caps each line at 500 characters and keeps the start of a long line, and it can drop the last line entirely, which breaks Decision 3. Update the truncation row of the TESTS table to match. Add a TESTS row where stderr is one line longer than 500 characters, and assert that the line's last characters appear in the error.
- In pr_info/steps/step_1.md (around line 29), stop running `check_tool_missing_error` on every result. Call it only inside the could-not-run block and the `execution_error` branch, so a valid JSON result without bit 32 is never replaced by "pylint is not installed". Keep the existing `No module named pylint` TESTS row. Add a row where a valid JSON result has stderr mentioning `No module named pylint_django`, and assert that its findings are still reported.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-27

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
