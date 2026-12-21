# review-plan review log 1

## Round 1 — 2026-12-21

**Findings**:

`pr_info/steps/step_1.md:52` — high — `_read_test_dirs` can now raise: `ValueError` for an invalid `pytest.toml`, and `OSError` when `_fallback_file` reads `tox.ini`/`setup.cfg`. Two callers aren't ready for that. `_resolve_source_dirs` calls it outside its `try` (`project_config.py:353-355`), so `resolve_source_directories`/`resolve_coverage_source` (used by deptry, toolkit check and `coverage_store.py:400`) would raise instead of returning their error string. `resolve_target_directories` catches only `ValueError`, which breaks its "Never raises" promise. The plan should cover how these callers handle the new exceptions and add a test.
`pr_info/steps/step_2.md:58` — medium — The locator needs the pyproject `[tool]` tables up front, so `read_pytest_config` (and the step 3 verify item, `step_3.md:50`) parses `pyproject.toml` before checking `pytest.toml`/`pytest.ini`. An invalid `pyproject.toml` next to a winning dedicated file then gives `None`, or an "Invalid pyproject.toml" `pytest config` error. Today the dedicated file is named as `not_read`, and pytest itself reads `pytest.toml` without parsing pyproject. Check dedicated files before loading pyproject, or pass a loader, and add a test.
`pr_info/steps/step_1.md:115` — low — Decision 4 says wrong-type `testpaths` falls back "with a warning", but `resolve_test_paths` drops `warnings` (`project_config.py:195`) and returns note `None`. No step shows or tests the warning reaching the user for `[tool.pytest] testpaths = "checks"`.
`pr_info/steps/step_4.md:60` — low — The `markers` help text in `checker_tools/pytest_tool.py:131` ("`markers` in `[tool.pytest.ini_options]` / `[tool.pytest]`") doesn't mention `pytest.toml`. It isn't in the step 4 list, and the HOW search pattern `ini_options] testpaths` misses it.

**Decisions**:

tasks

- In pr_info/steps/step_1.md (around line 52), say how callers handle the new exceptions from `_read_test_dirs` (ValueError for an invalid pytest.toml, OSError from `_fallback_file` reading tox.ini/setup.cfg). `_resolve_source_dirs` (project_config.py:353-355) must call it inside its try, or catch these exceptions and turn them into its error string, so `resolve_source_directories`/`resolve_coverage_source` still return an error string instead of raising. `resolve_target_directories` must also catch OSError to keep its 'Never raises' promise. Add test items covering both callers with an invalid pytest.toml and an unreadable fallback file.
- In pr_info/steps/step_2.md (around line 58) and the verify item at step_3.md:50, change `read_pytest_config` to check for the dedicated pytest.toml/pytest.ini before it parses pyproject.toml, or to take a lazy loader. Then an invalid pyproject.toml next to a winning dedicated file doesn't cause None or an 'Invalid pyproject.toml' error, which matches pytest's own precedence. Add a test item: valid pytest.toml plus invalid pyproject.toml → the pytest.toml config is read.
- In pr_info/steps/step_1.md (Decision 4, around line 115), make the plan match the behaviour. `resolve_test_paths` drops `warnings` (project_config.py:195), so remove the claim that wrong-type `testpaths` falls back 'with a warning', or add a step that puts the warning in the returned note, with a test for `[tool.pytest] testpaths = "checks"`.
- In pr_info/steps/step_4.md (around line 60), add the `markers` help text in checker_tools/pytest_tool.py:131 to the list of strings to update so it also mentions pytest.toml. Widen the HOW search pattern so it finds this text (e.g. search for `[tool.pytest]` rather than `ini_options] testpaths`).

**Changes**:

applied
applied
applied
applied
applied
