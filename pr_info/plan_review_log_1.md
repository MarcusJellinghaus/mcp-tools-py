# review-plan review log 1

## Round 1 — 2026-12-08

**Findings**:

`pr_info/steps/step_2.md:144` — medium — Same-key busy test only uses an own-name key (`slow_tool` twice). No runtime test has two different tools in a shared group (e.g. fakes registered as `move_symbol` and `rename_symbol`). So nothing checks that group members block each other, or that the busy reply names the tool holding the lock rather than the caller (issue Approach step 3). The group checks at lines 116–117 only compare map membership. Add a test case: fake A under one group name holds the lock, fake B under another member name gets `A is already running …`.
`pr_info/steps/step_2.md:144` — low — Test 2 doesn't say to wait for the first call's `started` event before sending the second call, or to set `release` in `finally`. Without the wait, the second call can take the lock first and the test is flaky.
`pr_info/steps/step_2.md:124` — low — The empty-holder branch in `locked_call` (line 80, `if h else _busy_message(None, 0)`) is only tested through the pure `_busy_message(None, 0.0)` unit test, not through the wrapper. A test that takes `guarded._locks[key]` directly, with no holder set, and checks for the generic line would cover that branch against the acceptance criterion.
`pr_info/steps/step_2.md:150` — low — Cancel test 4 checks the lock is still held after cancellation, but not that it is freed once the thread finishes. The issue's acceptance criterion is "until its thread finishes". After setting `release`, also assert that a third `slow_tool` call runs normally.

**Decisions**:

tasks

- In pr_info/steps/step_2.md (around line 144), add a runtime test case with two fakes registered under different names in one shared lock group (e.g. `move_symbol` and `rename_symbol`). Fake A holds the lock. Fake B is called while A is running. Assert that B gets the busy reply naming A (`move_symbol is already running …`), not B.
- In pr_info/steps/step_2.md test 2 (around line 144), say that the test waits for the first call's `started` event before sending the second call, and that it sets `release` in a `finally` block so a failing assertion cannot leave the thread hanging.
- In pr_info/steps/step_2.md cancel test 4 (around line 150), add a final check: after setting `release` and letting the worker thread finish, a third `slow_tool` call runs normally and is not refused as busy. This shows the lock is freed when the thread finishes.

**Changes**:

applied
applied
applied
applied

## Round 2 — 2026-12-08

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
