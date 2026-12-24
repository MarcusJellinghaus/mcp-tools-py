# review-implementation review log 1

## Round 1 — 2026-12-24

**Findings**:

Done reviewing: the diff is checked against #352, the plan and the open #353 branch.

`src/mcp_tools_py/utils/project_config.py:340` — medium — The new `_is_inside(key, folder_key)` has the same name and position as the helper in #353's open branch (PR #354), `_is_inside(inner, outer, skips_dot_folders)`, but a different signature. #352 says to reuse #353's check. Whichever PR merges second will hit a conflict or end up with two definitions, and the `python_layout.py:113` call breaks under #354's signature. Match #354's signature and call it with `skips_dot_folders=False`, or rebase onto #354 once it merges.
`src/mcp_tools_py/utils/python_layout.py:47` — low — `_is_listed` looks for `pyvenv.cfg` in every parent folder of every file, with no caching. That includes files inside covered folders, which `layout_verify` then drops anyway. The cost grows with files × depth on large repos, and file lookups are slow on Windows. Filter only the files that end up outside, or cache the venv check per folder.

**Decisions**:

tasks

- In src/mcp_tools_py/utils/project_config.py:340, change `_is_inside` to match the signature in #353's branch (PR #354), `_is_inside(inner, outer, skips_dot_folders)`, using the same parameter names and semantics. Update the call at src/mcp_tools_py/utils/python_layout.py:113 to pass `skips_dot_folders=False`. Adjust any tests that call `_is_inside` directly.
- In src/mcp_tools_py/utils/python_layout.py:47, stop running the `pyvenv.cfg` parent-folder lookup in `_is_listed` for files inside covered folders. Run the venv check only on files that `layout_verify` would report as outside the covered folders, or cache the result per folder so each folder is checked once. Add or adjust a test showing that venv files are still excluded from the outside list.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-24

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
