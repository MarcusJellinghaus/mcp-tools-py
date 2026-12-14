# review-plan review log 1

## Round 1 — 2026-12-14

**Findings**:

`pr_info/steps/step_6.md:14` — high — Step 6 changes `pytest_action_result`'s error summary, and `run_unattended` uses that summary as `failure`. `tests/test_toolkit_unattended.py::test_timeout_stops_run_and_keeps_earlier_findings` (lines 175–176) asserts that `"Subprocess timed out"` and `"Command:"` appear in the summary, so it fails after step 6. Step 6 doesn't list that file; the test is only rewritten in step 8, so step 6 can't end with green tests. Fix: relax or update those assertions in step 6, or merge steps 6 and 8.
`pr_info/steps/step_4.md:89` — high — The lint-imports test puts an `[Info: …]` line before `=== ERROR … ===`. Today `_run_lint_imports` reads the first non-empty line as the state header, so this report comes back `ok` and the test fails unless #331 (PR #332, still open) is merged first. Step 3 handles #331 only as "if already changed", and step 4 makes no change to how the state header is found. Fix: make step 4 depend on #331 being merged, or use a fixture without info lines, keeping header detection out of #330's scope.
`pr_info/steps/summary.md:39` — medium — The plan says "No new `ToolContext` field" and labels whatever is in `context.check_timeout` as the toolkit default. Issue decision 13 says "The separate default field on `ToolContext` (decision 4) covers both 600 s and 1800 s". The summary gives reasons for the choice but doesn't say it departs from decision 13. Either mark it as a deliberate deviation for the user to confirm, or add the field.
`pr_info/steps/step_6.md:32` — low — "Done when" says the decision 11/19 advice must not appear in toolkit summaries, but the findings path stays unchanged: `findings_summary=failed_summary` when there is a `count_line`, and `cap_problems` can still append `PROBLEMS_HINT` there. The plan should say this path is out of scope or handle it.

**Decisions**:

tasks

- In pr_info/steps/step_6.md, add tests/test_toolkit_unattended.py to the files changed and tell step 6 to update the assertions in test_timeout_stops_run_and_keeps_earlier_findings (lines ~175-176) that check for "Subprocess timed out" and "Command:" so they match the new error summary. Step 6 must end with green tests. Adjust step 8 so it does not repeat that change.
- In pr_info/steps/step_4.md (~line 89), change the lint-imports test fixture so the report has no `[Info: ...]` line before the `=== ERROR ... ===` header. That keeps state-header detection out of #330's scope, so the test does not depend on #331/PR #332 being merged.
- In pr_info/steps/summary.md (~line 39) and the affected step files, follow issue decisions 4 and 13: add a separate toolkit-default timeout field on ToolContext that covers both the 600 s and 1800 s defaults. Use it for the 'default' label instead of treating whatever is in context.check_timeout as the toolkit default. Remove the 'No new ToolContext field' statement.
- In pr_info/steps/step_6.md (~line 32), make the 'Done when' criterion consistent with the findings path. Either state that the findings_summary/cap_problems path (which can still append PROBLEMS_HINT) is out of scope and limit the criterion to error summaries, or add a step change that keeps the decision 11/19 advice out of toolkit findings summaries too.

**Changes**:

applied
applied
applied
applied
applied
