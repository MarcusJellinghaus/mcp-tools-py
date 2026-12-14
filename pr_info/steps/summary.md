# Summary — #335: check depths `quick` and `standard` run mypy + ruff; pylint only at `full`

## Goal

| Depth | Before | After |
|---|---|---|
| `quick` | mypy | mypy, ruff |
| `standard` | mypy, pylint | mypy, ruff |
| `full` | mypy, pylint, vulture, lint-imports, tach, ruff, bandit, deptry | unchanged |

pylint then runs only at `check@full`, in CI, and when the model is asked to
run `run_pylint_check`. Because ruff now runs in every gate, the toolkit's
ruff runner must never write files and must report a broken ruff run
(exit code 2) as an `error` instead of "no issues".

## Architectural / design changes

1. **`_CHECK_DEPTHS` is the single source of truth for the check depths.**
   `PythonToolkit.describe()` no longer hand-writes the `check` permission
   lists; it derives them:
   `f"mcp__mcp-tools-py__run_{tool.replace('-', '_')}_check"` per tool of each
   depth. This reproduces today's `full` list exactly. `verify("check")`
   already reads `_CHECK_DEPTHS["full"]` and stays unchanged.
2. **The toolkit's ruff runner reuses the MCP tool's command builder.**
   `code_checker_ruff.runners._build_ruff_command` becomes public
   (`build_ruff_command`). `toolkit_checks._run_ruff` builds its command
   with it, so the command always ends with `--no-fix --no-fix-only` before
   the target directories. A project's `[tool.ruff] fix = true` can no
   longer make the gate rewrite files.
3. **ruff exit code 2 is an `error`.** `_run_ruff` returns
   `status="error"` with ruff's stripped stderr as the summary, or
   `"ruff exited with code 2"` when stderr is empty. #330's `_name_error`
   (already applied in `_run_check`) collapses it to one line naming ruff
   and keeps multi-line stderr in `raw`. No new helper is needed.
4. **Timeouts are unchanged.** `_LONG_CHECK_TOOLS` stays `{mypy, pylint}`
   (600 s); ruff keeps the 120 s default. Only the `_LONG_CHECK_TIMEOUT`
   comment changes.
5. **Prompt text:** `check_instructions` drops "a check gate or" — no default
   binding runs `check@full`.
6. **No new modules in `src/`**, no new dependencies, no config changes.
   The existing monkeypatch seams (`toolkit_checks.execute_command`,
   `toolkit_checks.parse_ruff_json_output`) stay.

## Test design (KISS)

- Exact pins: `_EXPECTED_PERMISSIONS` (existing) and a new exact
  `_CHECK_DEPTHS` test, both in `tests/test_toolkit.py`. Together with
  `_record_timeouts` they cover depth contents and granted tools; no extra
  "pylint not called" test.
- Tests that run real ruff on `tmp_path` get an empty `ruff.toml` from the
  shared `_write_check_project`, so ruff never reads a parent or user config.
- #330's and #333's pylint tests move to `check@full` using the existing
  `_patch_full_depth_clean` plus a new `_FULL_CLEAN_SUFFIX` constant; the
  summary is stripped by known prefix/suffix, never split on `"; "`.
- New ruff-specific tests go in a new `tests/test_toolkit_check_ruff.py`
  (file-size limit of 750 lines); they run at `check@quick` with mypy and
  `execute_command` faked.

## Files

### Modified

| File | Change |
|---|---|
| `src/mcp_tools_py/toolkit_checks.py` | `_CHECK_DEPTHS`; `_LONG_CHECK_TIMEOUT` comment; `_run_ruff` uses `build_ruff_command`, exit 2 → `error` |
| `src/mcp_tools_py/toolkit.py` | `llm_permissions["check"]` derived from `_CHECK_DEPTHS`; `check_instructions` text |
| `src/mcp_tools_py/code_checker_ruff/runners.py` | `_build_ruff_command` → `build_ruff_command` |
| `tests/test_code_checker_ruff/test_runners.py` | follows the rename |
| `tests/test_toolkit.py` | `_EXPECTED_PERMISSIONS`; exact `_CHECK_DEPTHS` pin |
| `tests/test_toolkit_check.py` | `ruff.toml` in `_write_check_project`; `_FULL_CLEAN_SUFFIX`; standard-depth tests switch from pylint to ruff |
| `tests/test_toolkit_check_errors.py` | `_record_timeouts`; `TestRunCheckTimeout`; `TestCheckErrorSummaries` pylint tests at `full` |
| `tests/test_toolkit_check_pylint.py` | `_pylint_summary_part` runs `check@full` |
| `tests/test_toolkit_check_mypy.py` | its `_run_check` helper pins `quick` to mypy only, so exact mypy summaries stay valid |
| `tests/test_code_checker_mypy/test_integration.py` | `_write_plugin_crash_project` writes an empty `ruff.toml` (its toolkit test runs `check@quick`, now with real ruff) |
| `docs/architecture/architecture.md` | pylint sentence in "Conventions" |
| `docs/user-config.md` | `check@*` → `check@full` (3 places); placement of the `workers:` note |
| `docs/upgrade-notes.md` | new top entry for #335 |

### Created

| File | Content |
|---|---|
| `tests/test_toolkit_check_ruff.py` | `--no-fix --no-fix-only` in the gate's ruff command; exit 2 → one-line `error`, stderr in `raw`, fallback text |

## Steps

1. `step_1.md` — new depth contents, derived permissions, existing tests adapted.
2. `step_2.md` — `_run_ruff` never writes files; exit code 2 is `error`.
3. `step_3.md` — `check_instructions` text, docs and upgrade note.
