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

## Round 2 — 2026-12-21

**Findings**:

`pr_info/steps/summary.md:33` — medium — Explicit-path runs (`--test-folder`, or test files in `extra_args`, the usual way runs are made here) skip `resolve_test_paths`, so a project where `pytest.ini` wins gets no run message. The issue's acceptance asks for "a message in every test run"; the plan only notes the gap. Either add the config-problem note to explicit-path runs in `check_code_with_pytest` (runners.py:517) with a test, or get the issue owner to agree that only fallback runs get it.
`pr_info/steps/step_1.md:111` — low — `resolve_test_paths` still loads `pyproject.toml` before locating the config. So a valid `pytest.toml` next to an invalid `pyproject.toml` raises "Invalid pyproject.toml" on every test run, while step 3 (`step_3.md:72`) says verify reports no `pytest config` item for that project. Steps 2–3 use the lazy loader to match pytest's precedence, but step 1 doesn't. Use the lazy loader in `resolve_test_paths` too, or record the inconsistency as accepted.

**Decisions**:

tasks

- In pr_info/steps (summary.md:33 and the relevant step file), add a step so `check_code_with_pytest` (runners.py:517) also adds the config-problem note on explicit-path runs. These are runs given `--test-folder` or test files in `extra_args`, and the issue requires a message on every test run. Add a test item: a project where pytest.ini wins, run with an explicit test path, gets the note.
- In pr_info/steps/step_1.md (around line 111), make `resolve_test_paths` use the same lazy pyproject loader as steps 2-3. Then a valid pytest.toml next to an invalid pyproject.toml no longer raises 'Invalid pyproject.toml', which matches step_3.md:72. Add a test item for that case.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-21

**Findings**:

`pr_info/steps/step_1.md:80` — medium — The plan says callers of `get_test_directories` / `resolve_test_paths` "already catch" the new `OSError`, but two of them don't. `coverage_store.py:403-406` uses `contextlib.suppress(ValueError)` only, and `toolkit_pytest.collect_marks` (`toolkit_pytest.py:465`) catches only `ValueError`. When an existing `tox.ini` / `setup.cfg` can't be read, the `OSError` now escapes into coverage runs and the unattended marker collection, where `read_pytest_config` used to swallow it. Widen both to `(ValueError, OSError)` or correct the claim.

**Decisions**:

dismiss

**Changes**:

dismiss
