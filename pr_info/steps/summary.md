# Issue #369: Clean up the check configuration

## Goal

Close small gaps in the repo's own checks. One pull request, four commits.

| Step | Content |
|------|---------|
| 1 | import-linter: `ignored_imports` rename and the docs that follow from 2.18 |
| 2 | Suppression comments, with `BLE001` and `RUF100` turned on |
| 3 | `tools/` in mypy, pylint and local runs; `--strict` removed |
| 4 | Two documentation corrections |

## Already done in the plan commit

`pyproject.toml`: runtime dependency raised to `import-linter>=2.18`, with its
comment. Steps may not change dependencies, and the raise must not come after the
rename. No lockfile pins import-linter.

## Design changes

No module, layer or public API changes.

- **Ruff owns the broad-except check** (`BLE001`). A catch stays broad only with
  `# noqa: BLE001  # <reason>`, or where ruff accepts it (`raise ... from`,
  logging with the traceback).
- **Suppression comments are verified** (`RUF100`): an unneeded `noqa` fails.
- **Four catches become specific.** Any other exception now propagates instead of
  being swallowed or turned into the specific message:
  the two lint-imports config readers, the pytest temp folder cleanup, the jedi
  environment lookup.
- **`tools/` is a script directory**: formatter, ruff, pylint and mypy include it
  in local runs. vulture and bandit do not.
- **Settings in one place**: mypy strictness comes only from `pyproject.toml`.

## Files

No files or folders are created in the project, except these plan files.

Step 1:
- `.importlinter`
- `docs/architecture/architecture.md`
- `docs/upgrade-notes.md`
- `tests/test_target_scripts_contract.py`

Step 2:
- `pyproject.toml`
- `src/mcp_tools_py/log_utils.py`, `main.py`
- `src/mcp_tools_py/utils/`: `file_utils.py`, `subprocess_runner.py`,
  `text_limit.py`, `tool_wrapper.py`, `user_app_data.py`,
  `target_scripts/probe.py`, `target_scripts/collect_markers.py`
- `src/mcp_tools_py/refactoring/`: `jedi_tools.py`, `rope_cli.py`, `rope_tools.py`
- `src/mcp_tools_py/code_checker_pytest/`: `models.py`, `runners.py`,
  `coverage_store.py`
- `src/mcp_tools_py/code_checker_lint_imports/runners.py`
- `tests/`: `test_final_validation.py`, `test_refactoring/test_jedi_tools.py`,
  `test_refactoring/test_rope_tools.py`, `test_tool_concurrency.py`,
  `test_pytest_tool_workers.py`, `test_toolkit_environment.py`
- `tests/test_code_checker_pytest/`: `test_config_notes_reply.py`,
  `test_report_tail_reply.py`, `test_output_budget.py`, `test_verdict.py`,
  `test_integration_marker_hint.py`

Step 3:
- `pyproject.toml`
- `.github/workflows/ci.yml`
- `CONTRIBUTING.md`

Step 4:
- `src/mcp_tools_py/checker_tools/lint_imports_tool.py`
- `docs/pyproject-configuration.md`

## Out of scope

`PLC0415`, `upstream-mypy-check.yml`, vulture and bandit folders.
