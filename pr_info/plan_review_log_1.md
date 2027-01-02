# review-plan review log 1

## Round 1 — 2027-01-02

**Findings**:

`pr_info/steps/step_1.md:5` — medium — The prompt follows only "the rules in the summary", not the "After each move" list, but step 1 moves fixtures, helpers and tests with `move_symbol`. The issue requires the `src.mcp_tools_py` → `mcp_tools_py` replacement and hand import repair for the test splits too, so step 1 should name that list.
`pr_info/steps/step_2.md:24` — medium — The list of files needing new `rename_symbol` imports leaves out `tests/test_refactoring/test_rope_tools.py`, which imports `rename_symbol` from `rope_tools`. That import has to be removed once the function and its tests have moved, or the file fails at collection.
`pr_info/steps/step_3.md:24` — medium — The list of files needing new imports leaves out `tests/test_refactoring/test_rope_tools.py`, which imports `move_module`, `_is_git_repo` and `_is_git_tracked` from `rope_tools`. Those imports have to be removed once the code and tests have moved.

**Decisions**:

tasks

- In `pr_info/steps/step_1.md` (around line 5), make the prompt require the summary's "After each move" list as well as "the rules in the summary", so the `src.mcp_tools_py` → `mcp_tools_py` replacement and the hand import repair also apply to the fixtures, helpers and tests moved with `move_symbol`.
- In `pr_info/steps/step_2.md` (around line 24), add `tests/test_refactoring/test_rope_tools.py` to the import changes: remove its `rename_symbol` import from `rope_tools` once the function and its tests have moved.
- In `pr_info/steps/step_3.md` (around line 24), add `tests/test_refactoring/test_rope_tools.py` to the import changes: remove its `move_module`, `_is_git_repo` and `_is_git_tracked` imports from `rope_tools` once the code and tests have moved.

**Changes**:

applied
applied
applied
applied

## Round 2 — 2027-01-02

**Findings**:

`pr_info/steps/step_4.md:16` — low — The step does not say what happens to the comment `# A just-killed child may still hold file handles on Windows.` in `rope_tools.py`. It describes the `_CLEANUP_*` constants and is likely to stay behind above `RopeStatus` when `move_symbol` moves them, so the step should say to move it with them into `move_symbol.py`.

**Decisions**:

dismiss

**Changes**:

dismiss
