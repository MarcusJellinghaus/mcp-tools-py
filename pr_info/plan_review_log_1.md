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
