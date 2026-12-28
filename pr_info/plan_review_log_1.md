# review-plan review log 1

## Round 1 — 2026-12-28

**Findings**:

`pr_info/steps/step_3.md:195` — high — The TESTS item converts only `TestRunTestPathsNote.test_skipped` to a NO_TESTS failure. Other toolkit tests also expect `skipped` from "No Tests Found" text in an ERROR verdict: `test_toolkit_test.py::test_error_no_tests_found_is_skipped`, `test_toolkit_test_errors.py::test_skipped_is_one_line_with_details_in_raw`, `_skipped()` in `test_toolkit_unattended.py`, and `test_toolkit_workers.py::test_skipped_carries_workers_note` (the last one has a report and exit 5). With the new helper default (ERROR → `FailureKind.ERROR`) all of them turn into `error`. List each one as `failure=RunFailure(FailureKind.NO_TESTS, …)` with no report. Otherwise the implementer may change the assertions to `error`, and the tests for `skipped` are lost.
`pr_info/steps/step_3.md:164` — high — The helper passes `**notes: Any` on to `PytestRun`. Existing callers pass `timed_out=True`, `error_message=` and `stderr=` (`test_toolkit_unattended.py` `_timed_out` and line 197; the dicts in `test_toolkit_test_errors.py` once step 1 converts them). `PytestRun` has no such fields, so these calls raise `TypeError`. The TESTS item doesn't say how to map them to `failure=RunFailure(FailureKind.TIMEOUT/ERROR, message, stderr=…)`. Replace `**notes` with explicit keyword arguments: `test_paths_note`, `workers_note`, `workers_serial`.
`pr_info/steps/step_3.md:101` — medium — HOW calls `mkdtemp` → `_build_command` before the `try`/`finally`. `_build_command` calls `resolve_test_paths`, which raises `ValueError` on a bad `testpaths`. When `run_tests` is called directly, the temp folder then leaks. Today the outer `try` covers command building. The `finally` must also cover `_build_command` and `_build_env`.
`pr_info/steps/step_3.md:1` — medium — Step 3 changes 5 source files and about 35 test files in one commit, too much for one LLM context. The issue requires only the return type, its callers and the helper to change together. Extracting `_build_command` and `_build_env` from `run_tests` doesn't change behaviour and is covered by the existing tests. Move that extraction into its own step before step 3.
`pr_info/steps/step_3.md:117` — low — `pytest_config_problem(...) or resolve_test_paths(...)[1]` is not today's if/else. With explicit test paths and no config problem, it would call `resolve_test_paths`, which can raise on a bad `testpaths`. Write it as the if/else from today's code.
`pr_info/steps/step_4.md:38` — low — The upgrade note (and `summary.md:20`) lists `no_tests` as an `error_type` value. NO_TESTS writes no error record, so only `timeout` and `error` can appear.
`pr_info/steps/summary.md:166` — low — The new `tests/test_code_checker_pytest/test_runner_failures.py` is created unconditionally, so the tests for `runners.py` end up in a third file. Step 3's precondition only allows that when `test_runners.py` would exceed 750 lines. Make the new file conditional on that limit, as the precondition says.

**Decisions**:

tasks

- In pr_info/steps/step_3.md (TESTS item near line 195), list every test that today expects `skipped` from "No Tests Found" text in an ERROR verdict and say each must be built with `failure=RunFailure(FailureKind.NO_TESTS, ...)` and no report, so it still asserts `skipped`: `TestRunTestPathsNote.test_skipped`, `test_toolkit_test.py::test_error_no_tests_found_is_skipped`, `test_toolkit_test_errors.py::test_skipped_is_one_line_with_details_in_raw`, the `_skipped()` helper in `test_toolkit_unattended.py`, and `test_toolkit_workers.py::test_skipped_carries_workers_note` (drop its report and exit 5). Also state that their assertions must not change to `error`.
- In pr_info/steps/step_3.md (helper near line 164), replace `**notes: Any` with explicit keyword arguments `test_paths_note`, `workers_note` and `workers_serial`. Add mapping instructions for current callers: `timed_out=True` becomes `failure=RunFailure(FailureKind.TIMEOUT, message)`, and `error_message=`/`stderr=` become `failure=RunFailure(FailureKind.ERROR, message, stderr=...)`. Cover the `_timed_out` helper and line 197 in `test_toolkit_unattended.py` and the converted dicts in `test_toolkit_test_errors.py`.
- In pr_info/steps/step_3.md (HOW near line 101), move the `_build_command` and `_build_env` calls inside the `try`/`finally` that removes the `mkdtemp` folder, so a `ValueError` from `resolve_test_paths` cannot leak the temp folder. Add a test for this case: a bad `testpaths` with `run_tests` called directly removes the temp folder.
- Split the plan: add a new step before the current step 3 that only extracts `_build_command` and `_build_env` from `run_tests`, with no behaviour change and the existing tests as coverage. Remove that extraction from step 3 and renumber the later steps and summary.md to match.
- In pr_info/steps/step_3.md (near line 117), replace `pytest_config_problem(...) or resolve_test_paths(...)[1]` with the if/else structure of today's code, so `resolve_test_paths` is not called when explicit test paths are given.
- In pr_info/steps/step_4.md (line 38) and pr_info/steps/summary.md (line 20), remove `no_tests` from the listed `error_type` values. Only `timeout` and `error` can appear, because NO_TESTS writes no error record.
- In pr_info/steps/summary.md (line 166) and step 3, create `tests/test_code_checker_pytest/test_runner_failures.py` only if adding the new tests to `test_runners.py` would take it past 750 lines, as step 3's precondition says. Otherwise add the tests to `test_runners.py`.

**Changes**:

applied
applied
applied
applied
applied
applied
applied
applied

## Round 2 — 2026-12-28

**Findings**:

pr_info/steps/step_4.md:177 — high — The helper mapping leaves out two keyword arguments that tests pass today. `test_checker_tools_exit5.py` calls `make_pytest_results(RunStatus.ERROR, [_NO_TESTS], skip_report=...)` three times, and the `_results` helper in `test_code_checker_pytest/test_config_notes_reply.py` passes `marker_error=`. The new keyword-only signature at step_4.md:160-166 accepts neither, so these calls raise `TypeError`. Add both to the mapping: `skip_report=` → `failure=RunFailure(FailureKind.NO_TESTS, <message>, skip_report=...)`, and `marker_error=` → `failure=RunFailure(FailureKind.ERROR, <message>, marker_error=...)` together with `exit_code=4`.
pr_info/steps/step_4.md:206 — medium — The list of `pytest.raises` blocks to turn into checks of the returned `PytestRun` names only three files. It leaves out `tests/test_error_transparency.py:81` and `:91`: two `pytest.raises(RuntimeError)` blocks around `run_tests`, for missing pytest and for no report file. Today these raise; after the change they return a failure, so the tests break. Add the file to this item.

**Decisions**:

tasks

- In pr_info/steps/step_4.md (helper mapping near line 177), add mappings for the two keyword arguments that the signature at lines 160-166 rejects. Map `skip_report=` to `failure=RunFailure(FailureKind.NO_TESTS, <message>, skip_report=...)`; it is used by the three `make_pytest_results(RunStatus.ERROR, [_NO_TESTS], skip_report=...)` calls in `test_checker_tools_exit5.py`. Map `marker_error=` to `failure=RunFailure(FailureKind.ERROR, <message>, marker_error=...)` with `exit_code=4`; it is used by the `_results` helper in `tests/test_code_checker_pytest/test_config_notes_reply.py`. Name both call sites in the mapping.
- In pr_info/steps/step_4.md (near line 206), add `tests/test_error_transparency.py` to the list of `pytest.raises` blocks to convert. Its two `pytest.raises(RuntimeError)` blocks around `run_tests` (line 81, missing pytest; line 91, no report file) must become assertions on the returned `PytestRun` failure: its kind and its message.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-28

**Findings**:

pr_info/steps/step_4.md:222 — high — The plan misses two integration test files: `tests/test_code_checker_pytest/test_integration_env.py` (five calls) and `tests/test_code_checker_pytest/test_integration_show_output.py` (one call). Both call `run_tests` directly and read the return value as a `PytestReport` (`report = run_tests(...)`, then `report.summary.passed`). Once `run_tests` returns `PytestRun`, they break. Neither file is in the TESTS "Change" list, in the "run once" integration list at step_4.md:273-277, or in the file list in summary.md:154-160, so the step's TESTS item doesn't match the change. Add both files to all three lists and switch them to `run.report` (or assert `run.failure is None` first).

**Decisions**:

tasks

- In pr_info/steps/step_4.md, add `tests/test_code_checker_pytest/test_integration_env.py` (five `run_tests` calls) and `tests/test_code_checker_pytest/test_integration_show_output.py` (one call) to three lists: the TESTS "Change" list near line 222, the integration "run once" list at lines 273-277, and the file list in pr_info/steps/summary.md lines 154-160. In each of these tests, assert `run.failure is None`, then read the report as `run.report`, e.g. `run.report.summary.passed`, instead of using the return value as a `PytestReport`.

**Changes**:

applied
applied

## Round 4 — 2026-12-28

**Findings**:

pr_info/steps/step_4.md:222 — high — The TESTS "Change" list claims to name every test that reads dict keys of the result, but it leaves out five integration files that do: `test_integration_collection_errors.py`, `test_integration_extra_args.py`, `test_integration_marker_hint.py`, `test_integration_workers.py` and `test_integration_xdist_collection.py`. For example, `results["summary"]["deselected"]` at `test_integration_extra_args.py:106` and `results["summary"]["passed"]` at `test_integration_marker_hint.py:206`. These files appear only in the "run once" list at line 278, which says to run them, not to change them. Add them to the Change list and say how to read the result: `run.report.summary.<field>` instead of `results["summary"][...]`, `run.verdict` instead of `results["verdict"]`.

**Decisions**:

tasks

- In pr_info/steps/step_4.md, add five integration files to the TESTS "Change" list near line 222: `test_integration_collection_errors.py`, `test_integration_extra_args.py`, `test_integration_marker_hint.py`, `test_integration_workers.py` and `test_integration_xdist_collection.py`. They are currently only in the "run once" list at line 278. Say how to rewrite their reads: dict reads such as `results["summary"]["deselected"]` (`test_integration_extra_args.py:106`) and `results["summary"]["passed"]` (`test_integration_marker_hint.py:206`) become `run.report.summary.<field>`, and `results["verdict"]` becomes `run.verdict`. Add the five files to the file list in pr_info/steps/summary.md too.

**Changes**:

applied

## Round 5 — 2026-12-28

**Findings**:

pr_info/steps/step_4.md:213 — high — The TESTS "Change" list doesn't cover the unit tests that patch `runners.run_tests`. These are in `tests/test_code_checker/test_runners.py`, `tests/test_code_checker_pytest/test_runners.py`, `test_test_paths_runner.py` and `test_workers_runner.py`, 17 mock sites in all. Some set `mock_run_tests.return_value = PytestReport(...)` (e.g. `test_code_checker_pytest/test_runners.py:218`, `:279`). Once `check_code_with_pytest` calls `dataclasses.replace` on what `run_tests` returns, and no longer computes `classify_run` itself, those mocks break. Each must return `PytestRun(classify_run(report), code, report=report)`. Others raise an exception with attached attributes: `test_skip_report_from_attribute` (`test_code_checker_pytest/test_runners.py:162-174`) imports `_SKIP_REPORT_ATTR` at line 17, a constant step 4 deletes. That test has to go, since the new exit-5 runner test covers the same path, or switch to returning a `NO_TESTS` failure. Neither change is listed, so the step's TESTS item doesn't match the change.

**Decisions**:

tasks

- In the TESTS "Change" list in pr_info/steps/step_4.md (near line 213), add the unit tests that patch `runners.run_tests`. They are in `tests/test_code_checker/test_runners.py`, `tests/test_code_checker_pytest/test_runners.py`, `test_test_paths_runner.py` and `test_workers_runner.py`: 17 mock sites in all. Each mock that sets `return_value = PytestReport(...)` must return `PytestRun(classify_run(report), code, report=report)` instead (e.g. `test_code_checker_pytest/test_runners.py:218`, `:279`). Each mock that raises an exception with attached attributes must return a `PytestRun` carrying the matching `RunFailure`. Convert `test_skip_report_from_attribute` (`test_code_checker_pytest/test_runners.py:162-174`) so the mock returns a `PytestRun` with `failure=RunFailure(FailureKind.NO_TESTS, <message>, skip_report=...)`, and remove the `_SKIP_REPORT_ATTR` import at line 17. Add these files to the file list in pr_info/steps/summary.md.

**Changes**:

applied
