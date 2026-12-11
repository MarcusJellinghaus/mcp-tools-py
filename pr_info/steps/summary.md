# Summary — #328: one diagnosing WARNING for an empty `test@unattended` marker group

## Goal

`test@unattended` runs a `unit` group plus one pytest call per registered
`*integration` marker that is not in `UNATTENDED_EXCLUDED_MARKERS`. When an
integration group selects no tests (pytest exit 5), today's run logs
`ERROR` / `WARNING` / `ERROR` without a reason. After this change:

- Exit 5 logs nothing in `code_checker_pytest/runners.py`. It is still raised as
  `ValueError("No Tests Found: …")`, so `skipped`, `skip_report` and the
  `run_pytest_check` reply stay the same.
- An empty **integration** group logs exactly **one WARNING** that names the
  cause. The reason is also appended to the group's summary line. An empty
  `unit` group gets no WARNING.
- `PythonToolkit.verify(project_dir, "test")` adds one `warning` row per empty
  integration group, with the same message.

## Messages (built by `diagnose_group`)

| Case | Message |
|---|---|
| No test carries the marker | `pytest marker "abc": registered, but no test uses it - remove it from the markers list` |
| All carriers also carry an excluded marker | `pytest marker "integration": no tests selected - its 2 tests also carry "claude_cli_integration" (excluded). Remove the marker or the second tag` |
| All carriers already ran in an earlier group | `pytest marker "abc": no tests selected - its 4 tests already run in group "git_integration"` |
| Mixed (excluded wins per test) | `pytest marker "abc": no tests selected - of its 5 tests, 2 also carry "claude_cli_integration" (excluded), 3 already run in group "git_integration"` |
| Diagnosis failed (run time only) | `pytest marker "abc": no tests selected (reason unknown: <cause>)` |

For a count of 1 the noun and verb are singular (`its 1 test also carries`). Several markers or groups are listed
comma-separated and quoted (`"a", "b"`), and `group` becomes `groups` when
there is more than one.

## Architectural / design changes

1. **No logging for exit 5 in the runner.** `run_tests` and
   `check_code_with_pytest` skip their ERROR/WARNING lines when pytest's exit
   code is 5. There is no new exception class: the exit code is already known
   in `run_tests` (the `exit_code` local) and in `check_code_with_pytest` (the
   `pytest_exit_code` attribute). Real errors keep their levels.
2. **New target script `utils/target_scripts/collect_markers.py`.** It is run by
   absolute path under the project interpreter, which doesn't have
   mcp_tools_py installed. Precedent: `probe.py`. The script:
   - sets `sys.path[0]` to the cwd, as `python -m pytest` does;
   - runs `pytest.main([...args, "--collect-only", "-q"])` with a
     `pytest_collection_finish` hook that is a module-level function;
   - writes `{nodeid: [marker names from item.iter_markers()]}` as JSON to the
     output file given as its first argument.

   It imports only the standard library and pytest. pytest is a main
   dependency, so deptry is fine, and the importlinter contract forbids only
   `mcp_tools_py.*`.
3. **Two new functions in `toolkit_pytest.py`.** There is no new module, and
   `toolkit_pytest` still never imports `toolkit`.
   - `collect_marks(context, names, extra_args) -> dict[str, list[str]] | str`
     runs the script once with the real run's arguments: `-m "<n1> or <n2> …"`,
     `--rootdir`, the test paths and `extra_args`. It uses cwd = project dir,
     the venv bin on PATH and timeout `context.resolve_timeout("pytest")`. A
     `str` result means failure. The explicit `-m` overrides any `-m` in the
     project's `addopts`, as the real run's `-m` does.
   - `diagnose_group(name, earlier, excluded, marks) -> str | None` is a pure
     function of set logic over the per-test marker names. It returns None
     when the group selects at least one test.
4. **`run_unattended` gains an `excluded` parameter.** After the group loop, if
   any integration group came back `skipped`, it calls `collect_marks` **once**,
   logs one WARNING per empty integration group, and appends
   ` - <message>` to that group's summary line. Normal runs pay nothing extra.
5. **`PythonToolkit.verify(…, "test")`** adds the marker-group rows from a new
   helper, `_marker_group_items(context)` in `toolkit.py`:
   - one `warning` row `marker:<name>` per empty integration group;
   - one `warning` row `marker groups` when the markers can't be read or the
     collection fails;
   - no collection when the project has no integration groups.

   `verify(None)` is unchanged, which avoids the cost of a whole-suite
   collection.

Unchanged: `pytest_action_result` (still keys on "No Tests Found"),
`checker_tools/pytest_tool.py`'s own `ERROR: Pytest execution failed`, the
"Pytest execution completed" message, and `test@quick` / `standard` / `full`.
These depths now simply log nothing for an empty run.

## Files

| File | Change |
|---|---|
| `src/mcp_tools_py/code_checker_pytest/runners.py` | modify — no ERROR/WARNING for exit 5 |
| `src/mcp_tools_py/utils/target_scripts/collect_markers.py` | **create** — collection script |
| `src/mcp_tools_py/utils/target_scripts/__init__.py` | modify — docstring: this script also imports pytest |
| `src/mcp_tools_py/toolkit_pytest.py` | modify — `diagnose_group`, `collect_marks`, `run_unattended(…, excluded)` |
| `src/mcp_tools_py/toolkit.py` | modify — pass `excluded`; `_marker_group_items` in `verify("test")` |
| `tests/test_code_checker_pytest/test_runners.py` | modify — log-level tests |
| `tests/test_toolkit_markers.py` | modify (file exists) — extend it with `edit_file`, not `save_file`: add `TestDiagnoseGroup` and `TestCollectMarks` next to the existing `TestQuickMarkerSelection`, `TestMarkerReadPath` and `TestQuickMarkerRealRun`, which stay unchanged |
| `tests/test_toolkit_unattended.py` | modify — WARNING and summary tests; patch `collect_marks` in `_run` |
| `tests/test_toolkit_verify.py` | modify — verify-row tests; autouse patch of `_registered_markers` |
| `docs/architecture/architecture.md` | modify — target_scripts entry |
| `docs/upgrade-notes.md` | modify — new entry |
| `docs/pyproject-configuration.md` | modify — timeout table row for `test@unattended` |

## Steps

1. `step_1.md`: the runner stops logging exit 5.
2. `step_2.md`: the pure `diagnose_group`.
3. `step_3.md`: the `collect_markers.py` script and `collect_marks`.
4. `step_4.md`: `run_unattended` logs one WARNING per empty integration group.
5. `step_5.md`: `verify("test")` reports empty groups as `warning` rows.
6. `step_6.md`: docs.
