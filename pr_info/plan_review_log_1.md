# review-plan review log 1

## Round 1 — 2026-12-11

**Findings**:

pr_info/steps/summary.md:92 — high — The plan says to **create** `tests/test_toolkit_markers.py`, and `pr_info/steps/step_2.md:14` calls it "a new file". The file already exists and holds `TestQuickMarkerSelection`, `TestMarkerReadPath` and `TestQuickMarkerRealRun`. Creating it with `save_file` would delete those tests. Both places should say "extend the existing file" and add `TestDiagnoseGroup` and `TestCollectMarks` next to the existing classes.
pr_info/steps/step_4.md:81 — medium — The extended `test_two_marker_test_runs_once` checks only the summary line. It is the only test where the real runner and the new toolkit logging run together, because every other step-4 test patches `check_code_with_pytest`. Add a `caplog` check that the run logs exactly one WARNING and no ERROR records from any logger, which is the issue's end-to-end acceptance criterion.

**Decisions**:

tasks

- In pr_info/steps/summary.md:92 and pr_info/steps/step_2.md:14, replace the instruction to create `tests/test_toolkit_markers.py` as a new file. The file already exists. Change both places to say: extend the existing file with edit_file (not save_file), add `TestDiagnoseGroup` and `TestCollectMarks` next to the existing `TestQuickMarkerSelection`, `TestMarkerReadPath` and `TestQuickMarkerRealRun` classes, and leave those classes unchanged.
- In pr_info/steps/step_4.md:81, add a `caplog` assertion to the extended `test_two_marker_test_runs_once`. Capture at WARNING level across all loggers and check that the run logs exactly one WARNING record and no ERROR records. This covers the issue's end-to-end acceptance criterion with the real runner.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-11

**Findings**:

pr_info/steps/step_1.md:49 — high — Tests 1–2 assert that no WARNING or higher record comes from `mcp_tools_py.code_checker_pytest.runners`. But `run_tests` always logs a WARNING, "Detected nested pytest execution" (`runners.py:191`), whenever `PYTEST_SUBPROCESS_DEPTH` is not `"0"`. The mandated `run_pytest_check` runner sets it to `"1"` for the test process. These tests would fail under the MCP runner and pass in plain CI. Add `monkeypatch.delenv("PYTEST_SUBPROCESS_DEPTH", raising=False)`, or assert only that the "Pytest execution failed", "Error during pytest execution" and "Pytest code check failed" records are absent.
pr_info/steps/step_4.md:84 — high — The new caplog assertion in `test_two_marker_test_runs_once` expects exactly one WARNING on the root logger. The real run calls `run_tests` once per group, three times, and under `run_pytest_check` each call logs "Detected nested pytest execution" (`runners.py:191`). The test would see 4 WARNINGs and fail. Clear `PYTEST_SUBPROCESS_DEPTH` with `monkeypatch.delenv`, or count only WARNING records from `mcp_tools_py.toolkit_pytest` and keep the root-wide "no ERROR" check.

**Decisions**:

tasks

- In pr_info/steps/step_1.md:49, tell tests 1–2 to call `monkeypatch.delenv("PYTEST_SUBPROCESS_DEPTH", raising=False)` before running. `runners.py:191` logs the 'Detected nested pytest execution' WARNING whenever that variable is set, and the MCP runner sets it, so the 'no WARNING or higher from mcp_tools_py.code_checker_pytest.runners' assertions would fail there and pass in plain CI.
- In pr_info/steps/step_4.md:84, change the caplog assertion in `test_two_marker_test_runs_once`. Use `monkeypatch.delenv("PYTEST_SUBPROCESS_DEPTH", raising=False)` so the nested-execution WARNING from `runners.py:191` is not logged once per group run. Then check exactly one WARNING record from `mcp_tools_py.toolkit_pytest`, and keep the check that no logger records an ERROR.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-11

**Findings**:

pr_info/steps/step_3.md:103 — medium — Test 1 puts `pytestmark = pytest.mark.integration` and the unmarked test both in `tests/test_x.py`. `pytestmark` marks every test in its module, so the "unmarked test is absent" assertion would fail as written. The `pytestmark` case needs its own file, e.g. `tests/test_y.py`.

**Decisions**:

dismiss

**Changes**:

dismiss
