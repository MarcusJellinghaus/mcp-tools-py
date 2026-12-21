# review-implementation review log 1

## Round 1 — 2026-12-21

**Findings**:

`src/mcp_tools_py/utils/project_config.py:228` — medium — Decision 4 requires a warning when the `tests` fallback is used because a TOML-mode `testpaths` (`[tool.pytest]`, `pytest.toml`) is not a list of strings. `resolve_test_paths` throws away the `_test_dirs_from` warning and returns `(["tests"], None)`, so the run's `test_paths_note` is empty and the fallback is silent. `tests/test_resolve_test_paths.py` (`_native('"checks"')` with `has_note=False`) locks this in. Fix: return the warning as the note.
`src/mcp_tools_py/checker_tools/pytest_tool.py:440` — low — When an INI file wins, a failing run shows two notes about the same thing: `addopts_notes` gives "pytest config is in pytest.ini, not read" and `test_paths_note` gives "pytest config is in pytest.ini, which mcp-tools-py does not read; move it…". Suppress the older "not read" line when `test_paths_note` already carries the config problem.
`src/mcp_tools_py/utils/project_config.py:224` — low — `resolve_test_paths` does not look at `-c`/`--config-file` in `extra_args`. If a project has `pytest.ini` and the caller passes `-c other.toml`, every run still says the config is in `pytest.ini` and that it is "Running 'tests'", but pytest actually reads the `-c` file.
`src/mcp_tools_py/utils/project_config.py:182` — low — The `get_test_directories` docstring now says it raises `OSError` when `pytest.toml`, `tox.ini` or `setup.cfg` can't be read. Its caller `coverage_store.py:403` suppresses only `ValueError`, so that `OSError` would now escape the coverage freshness check uncaught.

**Decisions**:

tasks

- In src/mcp_tools_py/utils/project_config.py around line 228, make resolve_test_paths return the warning from _test_dirs_from as the note when it falls back to ['tests'] because a TOML-mode testpaths ([tool.pytest] or pytest.toml) is not a list of strings, instead of returning None. Update tests/test_resolve_test_paths.py so the _native('"checks"') case expects a note (has_note=True) and checks that the note names the bad testpaths value.
- In src/mcp_tools_py/checker_tools/pytest_tool.py around line 440, when test_paths_note already reports the INI config problem (for example 'pytest config is in pytest.ini, which mcp-tools-py does not read; move it…'), leave out the separate 'pytest config is in <file>, not read' line from addopts_notes so a failing run shows the problem once. Add a test that a run with an INI config file produces exactly one such note.
- In coverage_store.py around line 403, catch OSError as well as ValueError around the get_test_directories call, because the get_test_directories docstring now says it can raise OSError when pytest.toml, tox.ini or setup.cfg can't be read. Add a test that an OSError from get_test_directories does not escape the coverage freshness check.

**Changes**:

applied
applied
applied
applied

## Round 2 — 2026-12-21

**Findings**:

`src/mcp_tools_py/toolkit_pytest.py:512` — low — `collect_marks` catches only `ValueError` from `resolve_test_paths`. The function now also reads `pytest.toml`, `.pytest.toml`, `tox.ini` and `setup.cfg`, and raises `OSError` when one of them can't be read. `verify` calls `collect_marks` at `toolkit.py:283` without a `try`, so that `OSError` crashes `verify` instead of becoming the "marker groups" warning. Catch `(ValueError, OSError)`, as `server.log_environment` and `coverage_store.freshness_roots` already do.

**Decisions**:

tasks

- In src/mcp_tools_py/toolkit_pytest.py around line 512, make collect_marks catch (ValueError, OSError) from resolve_test_paths instead of only ValueError. An unreadable pytest.toml, .pytest.toml, tox.ini or setup.cfg then becomes the 'marker groups' warning instead of crashing verify, which calls collect_marks without a try at toolkit.py:283. Add a test where resolve_test_paths raises OSError and verify returns the warning instead of raising.

**Changes**:

applied
applied

## Round 3 — 2026-12-21

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
