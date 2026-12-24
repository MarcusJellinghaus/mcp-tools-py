# review-implementation review log 1

## Round 1 — 2026-12-24

**Findings**:

`src/mcp_tools_py/utils/project_config.py:324` — low — The dot-folder exception in `_is_inside` (a `.tests` under `.` is kept) applies to bandit as well as mypy. mypy skips dot-folders when it walks a folder (confirmed in `mypy/find_sources.py:117`). bandit runs with `-r` and its default excludes skip only a few named dot-folders (`.git`, `.tox`, `.eggs`…), so for `[".", ".tests"]` bandit still reports findings in `.tests` twice. `tests/test_script_directories.py:213` (`dot-folder-kept`, run for both tools) locks in that duplicate. Issue #353 states the dot rule only in mypy's terms, so this is a corner case: either accept it and say so in the docs, or skip the dot-part check for bandit.

**Decisions**:

tasks

- In src/mcp_tools_py/utils/project_config.py (`_is_inside`, around line 324), apply the dot-folder exception only for mypy: mypy skips dot-folders when walking a directory, but bandit -r does not, so for bandit a dot-folder under a kept parent (e.g. `.tests` under `.`) must be dropped as covered to avoid duplicate findings. Add a parameter, or a separate path, so the bandit target-folder dedup ignores the dot-part check.
- Update tests/test_script_directories.py:213 (`dot-folder-kept`) so the dot-folder case is kept only for mypy, and add a bandit case asserting `[".", ".tests"]` reduces to `["."]`.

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
