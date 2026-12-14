# review-plan review log 1

## Round 1 — 2026-12-14

**Findings**:

`pr_info/steps/step_1.md:94` — medium — The plan renames the autouse fixture `_isolate_pytest_workers` to `_isolate_cpu_workers`, but `vulture_whitelist.py:69` still lists the old name. After the rename vulture will report `_isolate_cpu_workers` as unused, and the whitelist keeps a stale entry. Add `vulture_whitelist.py` to step 1's WHERE list and to the Modified list in `summary.md`.

`pr_info/steps/step_2.md:61` — medium — `_jobs_in_pyproject` only looks inside dict sub-tables of `[tool.pylint]`. pylint also reads a plain `jobs` key set directly under `[tool.pylint]` (the `else` branch of `config_file_parser.parse_toml_file`). With that spelling nothing is detected, so the plan adds its own `--jobs=N` on the command line. pylint lets the command line override config files, so the project's `jobs` loses, which breaks the issue's "project's pylint `jobs` wins" rule. Fix: also accept a non-dict `tools["pylint"]["jobs"]`, and add a test for it in `test_jobs.py` (`step_2.md:108`).

**Decisions**:

tasks

- In pr_info/steps/step_1.md, add vulture_whitelist.py to the WHERE list: when `_isolate_pytest_workers` is renamed to `_isolate_cpu_workers`, change the entry at vulture_whitelist.py:69 to the new name. Add vulture_whitelist.py to the Modified list in pr_info/steps/summary.md.
- In pr_info/steps/step_2.md (around line 61), change `_jobs_in_pyproject` so it also finds a plain `jobs` key set directly under `[tool.pylint]`, that is a non-dict `tools["pylint"]["jobs"]`, as well as `jobs` in dict sub-tables. The plan must not add `--jobs=N` when the project sets jobs either way. In the test list for test_jobs.py (step_2.md:108), add a test showing that a top-level `[tool.pylint] jobs = N` is detected.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-14

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
