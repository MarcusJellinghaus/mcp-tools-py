# review-plan review log 1

## Round 1 — 2026-12-14

**Findings**:

pr_info/steps/step_3.md:51 — low — The replacement text for the `workers:` placement note writes the separator as `` `\"; \"` ``. Copied literally, the backslashes would show up in `docs/user-config.md`. Write it as `` `"; "` ``.
pr_info/steps/step_1.md:60 — low — The renamed `test_standard_merges_mypy_clean_ruff_issue` (and `_concatenate`) still use `_PYLINT_ISSUE_SRC`, which now feeds a ruff `F401` test. Rename the constant (e.g. `_UNUSED_IMPORT_SRC`) so the test's intent reads true, as the issue's "rename or redocument" note asks.

**Decisions**:

tasks

- In pr_info/steps/step_3.md:51, change the separator in the replacement text for the `workers:` placement note from `` `\"; \"` `` to `` `"; "` `` so no literal backslashes end up in docs/user-config.md.
- In pr_info/steps/step_1.md around line 60, add an instruction to rename the `_PYLINT_ISSUE_SRC` constant to a name that matches its new ruff F401 use (e.g. `_UNUSED_IMPORT_SRC`) and to update every use, including `test_standard_merges_mypy_clean_ruff_issue` and the `_concatenate` test. This meets the issue's 'rename or redocument' requirement.

**Changes**:

applied
applied
applied — one correction: the _concatenate test doesn't use _PYLINT_ISSUE_SRC. Its only use is test_standard_merges_mypy_clean_ruff_issue, and the step now says so. The _concatenate test uses _BOTH_ISSUES_SRC, and that name is still accurate.

## Round 2 — 2026-12-14

**Findings**:

- pr_info/steps/step_1.md:76 — low — The list of tests that now run real ruff leaves out `tests/test_code_checker_mypy/test_integration.py::test_toolkit_plugin_crash_after_reveal_type_is_not_ok`. That test runs `check@quick` on `tmp_path` through `_write_plugin_crash_project`, which writes no `ruff.toml`, so ruff falls back to parent-directory and user config. The issue asks for a `[tool.ruff]` table or a faked `execute_command` in such tests. Its assertions still hold, because mypy's error dominates the merged status. Fix: write an empty `ruff.toml` in that helper, or fake `toolkit_checks.execute_command` in the test.

**Decisions**:

tasks

- In pr_info/steps/step_1.md around line 76, add `tests/test_code_checker_mypy/test_integration.py::test_toolkit_plugin_crash_after_reveal_type_is_not_ok` to the list of tests that now run real ruff. Also add an instruction to isolate that test as the issue requires: have `_write_plugin_crash_project` write an empty `ruff.toml` into `tmp_path`, so ruff doesn't pick up parent-directory or user config.

**Changes**:

applied
applied

## Round 3 — 2026-12-14

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
