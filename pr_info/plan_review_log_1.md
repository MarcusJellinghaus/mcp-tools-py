# review-plan review log 1

## Round 1 — 2026-12-28

**Findings**:

`pr_info/steps/step_6.md:106` — high — None of the client-session rows covers the issue's table row "`coverage=True` without coverage data, tests passed or `--collect-only` → true, and the message still contains the full test result". `coverage=True` passing is listed as false, because data exists. That row and its full-text requirement are tested only in the pure `run_is_tool_error` unit test. Add a row, e.g. `coverage=True` with `--collect-only`, or with the coverage read patched to return no data, that asserts `isError` true and that the text holds the test result.
`pr_info/steps/step_2.md:102` — medium — `tests/test_formatter_tools.py:31` builds `GuardedMCP(mock_mcp)` without `error_class`. It breaks in step 2, once `error_class` becomes a required keyword, but step 2's WHERE and TESTS don't list it.
`pr_info/steps/step_5.md:88` — medium — The existing tests to update leave out `tests/test_tool_availability/test_handler_short_circuit.py`, which asserts the returned lint-imports "unavailable" text and calls `run_tach_check`. They also leave out the lint-imports and tach tool tests in `tests/test_checker_tools.py`. Both assert returned texts that step 5 turns into `ToolFailure`.
`pr_info/steps/step_6.md:111` — medium — The existing tests to update leave out `tests/test_tool_availability/test_handler_short_circuit.py`. Its `test_pytest_unavailable_returns_error` and `test_pytest_json_report_missing_returns_error` assert returned texts that become `ToolFailure` in step 6.
`pr_info/steps/step_6.md:66` — low — `has_data = finished is not None and finished.data is not None` reads `finished`, which today is only assigned inside `if coverage_run is not None:`. The step must start `finished` as `None`, or the check fails when `coverage=False`.
`pr_info/steps/step_12.md:55` — low — The upgrade note says only toolkit `fix_text` gains the hint. After step 1, MCP tool replies that shorten one long line within budget also gain their hint, e.g. `PROBLEMS_HINT` or `_CONTRACT_HINT`. Step 1's TESTS (`pr_info/steps/step_1.md:82`) only names the report-budget and toolkit tests.

**Decisions**:

tasks

- In pr_info/steps/step_6.md (around line 106), add a client-session test row for the issue's table case "coverage=True without coverage data, tests passed or --collect-only → isError true": e.g. coverage=True with --collect-only, or with the coverage read patched to return no data. Assert that isError is true and that the reply text still holds the full test result.
- In pr_info/steps/step_2.md (around line 102), add tests/test_formatter_tools.py to WHERE and TESTS. Its GuardedMCP(mock_mcp) construction at line 31 must pass the now-required error_class keyword.
- In pr_info/steps/step_5.md (around line 88), add these to the existing tests to update: tests/test_tool_availability/test_handler_short_circuit.py (the lint-imports 'unavailable' text assertion and the run_tach_check call) and the lint-imports and tach tool tests in tests/test_checker_tools.py. Each must be changed to expect ToolFailure instead of returned text.
- In pr_info/steps/step_6.md (around line 111), add tests/test_tool_availability/test_handler_short_circuit.py to the existing tests to update. test_pytest_unavailable_returns_error and test_pytest_json_report_missing_returns_error must expect ToolFailure instead of returned text.
- In pr_info/steps/step_6.md (around line 66), state that `finished` is set to None before the `if coverage_run is not None:` block, so the `has_data` check works when coverage=False.
- In pr_info/steps/step_12.md (around line 55), correct the upgrade note: after step 1, MCP tool replies that shorten one long line within budget also gain their hint (e.g. PROBLEMS_HINT, _CONTRACT_HINT), not only toolkit fix_text. In pr_info/steps/step_1.md (around line 82), add to TESTS the MCP tool tests whose expected output now includes that hint.

**Changes**:

applied
applied
applied
applied
applied
applied
applied
