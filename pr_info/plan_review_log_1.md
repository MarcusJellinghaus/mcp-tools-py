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

## Round 2 — 2026-12-28

**Findings**:

`pr_info/steps/step_9.md:90` — medium — Step 9 adds its new rope tests (`_impl` statuses, `_run_rope_subprocess` mapping, `move_symbol` refused/failed, `move_module` left in place) to `tests/test_refactoring/test_rope_tools.py`. That file already has 712 lines, so these tests would push it past the 750-line limit. The issue says new tests go into new files: put them in a new file, e.g. `tests/test_refactoring/test_rope_outcome.py`.
`pr_info/steps/step_5.md:60` — medium — The tach raise condition only covers `result.raw is not None and return_code != 0`. When tach exits non-zero with no output, `run_tach_check` returns `TachResult(None, rc, [], None)` and the reply is "tach check failed (exit code N, no output)". The plan leaves that `isError: false`, but the issue's "crash, unreadable output → true" row covers it. Also raise when `return_code != 0 and result.raw is None and not result.diagnostics`, and add a client-session row (runner patched to return that result → true) to step 5's TESTS.
`pr_info/steps/step_6.md:58` — low — The issue says package names in `coverage_source` are refused "with a message that asks for a folder". The shared `check_named_paths` text in `pr_info/steps/step_3.md:75` ("not found or not a folder: pkg") does not ask for one. Give the exact `folders_only` message, e.g. "…; name a folder path (package names are not accepted)".
`pr_info/steps/step_7.md:54` — low — HOW calls `_progress_line(...)`, but `formatter/formatter_tools.py` has no such helper, and ALGORITHM builds the line inline. Either name `_progress_line` as a new helper in WHAT, or have HOW use the inline line from ALGORITHM.

**Decisions**:

tasks

- In pr_info/steps/step_9.md (around line 90), move the new rope tests out of tests/test_refactoring/test_rope_tools.py, which is already near the 750-line limit, into a new file such as tests/test_refactoring/test_rope_outcome.py. These are the _impl statuses, the _run_rope_subprocess mapping, move_symbol refused/failed and move_module left in place. Update WHERE and TESTS to match.
- In pr_info/steps/step_5.md (around line 60), extend the tach raise condition so it also raises ToolFailure when return_code != 0, result.raw is None and there are no diagnostics. This is the 'tach check failed (exit code N, no output)' case. Add a client-session row to step 5's TESTS: runner patched to return TachResult(None, rc, [], None) → isError true.
- In pr_info/steps/step_3.md (around line 75) and pr_info/steps/step_6.md (around line 58), give the exact folders_only refusal message for coverage_source and make it ask for a folder, e.g. 'not found or not a folder: pkg; name a folder path (package names are not accepted)'. Have the step 6 tests assert that wording.
- In pr_info/steps/step_7.md (around line 54), make HOW match ALGORITHM: build the progress line inline instead of calling the nonexistent _progress_line(...), or declare _progress_line as a new helper in formatter/formatter_tools.py under WHAT.

**Changes**:

applied
applied
applied
applied
applied

## Round 3 — 2026-12-28

**Findings**:

`pr_info/steps/step_5.md:96` — high — `tests/test_tool_availability/test_handler_short_circuit.py` builds a real `ToolServer` (FastMCP is patched, but tools still register through `GuardedMCP`/`wrap_tool` with `error_class=ToolError`). Its lint-imports "unavailable" test and `run_tach_check` test will therefore get `ToolError`, not `ToolFailure`. The TESTS item says `pytest.raises(ToolFailure)`, which would fail. Change it to `pytest.raises(ToolError)` with the same text.
`pr_info/steps/step_6.md:127` — high — Same problem: `test_pytest_unavailable_returns_error` and `test_pytest_json_report_missing_returns_error` call the tools through a real `ToolServer` (`_create_server` + `capture_tools`), so they will see `ToolError`. The TESTS item says `pytest.raises(ToolFailure)`. Change it to `pytest.raises(ToolError)`.
`pr_info/steps/step_6.md:108` — high — The collection-error row with `coverage=True` asserts "text says no coverage report was produced" for both `-n 0` and `-n 2`. The issue says pytest-cov mostly still writes its data under xdist, so the `-n 2` run will usually have data and show a digest instead. That assertion would then fail. Assert `isError` false for both runs, and the "no coverage report" text only for the serial run.

**Decisions**:

tasks

- In pr_info/steps/step_5.md (around line 96), change the TESTS item for tests/test_tool_availability/test_handler_short_circuit.py (the lint-imports 'unavailable' test and the run_tach_check test) from pytest.raises(ToolFailure) to pytest.raises(ToolError), with the same expected text. These tests build a real ToolServer, so GuardedMCP/wrap_tool turns the failure into ToolError.
- In pr_info/steps/step_6.md (around line 127), change the TESTS item for test_pytest_unavailable_returns_error and test_pytest_json_report_missing_returns_error from pytest.raises(ToolFailure) to pytest.raises(ToolError), with the same expected text. These tests call the tools through a real ToolServer (_create_server + capture_tools).
- In pr_info/steps/step_6.md (around line 108), change the coverage=True collection-error row: assert isError false for both the -n 0 and -n 2 runs, but assert the 'no coverage report was produced' text only for the serial (-n 0) run. Under xdist, pytest-cov usually still writes data and a digest is shown.

**Changes**:

applied
applied
applied
applied

## Round 4 — 2026-12-28

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
