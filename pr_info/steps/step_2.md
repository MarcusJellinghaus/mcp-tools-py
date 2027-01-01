# Step 2: Suppression comments, `BLE001` and `RUF100`

See [summary.md](./summary.md). One step because the three changes touch the same
lines: edit each line once.

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_2.md` and implement
> step 2 only. Start with the test changes. Turn `RUF100` on last. Add no helpers,
> new tests or per-file ignores. Run the project's checks and the tests named in
> the step. Do not edit `pr_info/TASK_TRACKER.md` beyond ticking your own tasks.

To measure a rule before it is on, use `--extend-select`, not `select`.

## TESTS (first)

- `tests/test_refactoring/test_jedi_tools.py`,
  `test_unusable_environment_is_reported_and_cached`: the mock raises
  `jedi.InvalidPythonEnvironment` instead of `RuntimeError`.
- `tests/test_final_validation.py`, `test_docstring_examples_execute`: remove the
  `try/except Exception`; keep the body.
- Slow/integration: `tests/test_refactoring/test_integration.py`,
  `tests/test_code_checker_lint_imports/test_bridge_integration.py`,
  `tests/test_environment_integration.py`,
  `tests/test_code_checker_pytest/test_integration_*.py`.

## WHAT: `except Exception` (paths under `src/mcp_tools_py/`)

No signatures or return values change. On every line below, drop the
`# pylint: disable=...` comment. Reuse an existing comment as the reason.

Specific errors:

| File, function | New clause |
|---|---|
| `code_checker_lint_imports/runners.py`, `_read_ini` | `except (OSError, ValueError, configparser.Error) as exc:` |
| same file, `_read_toml` | `except (OSError, ValueError) as exc:` |
| `code_checker_pytest/runners.py`, `shutil.rmtree` in `run_tests` | `except OSError as cleanup_error:` |
| `refactoring/jedi_tools.py`, `_get_project` | `except jedi.InvalidPythonEnvironment as exc:` |

jedi stays imported inside the function (`tests/test_lazy_imports.py`).

`utils/target_scripts/probe.py`, `_site_dirs`, the `sysconfig.get_paths()` block:
replace `try/except/pass` with `with contextlib.suppress(Exception):`, like the
two blocks after it. Its `# noqa: S110` goes too.

Broad on purpose, `# noqa: BLE001  # <reason>`:

| File, place | Reason |
|---|---|
| `code_checker_pytest/runners.py`, report parsing | unreadable or malformed report |
| same, `execute_command` call | the reply and the records keep the command |
| same, `check_code_with_pytest` | unforeseen only; expected failures are values |
| `refactoring/rope_cli.py`, `main` | process boundary: every failure is reported as JSON |
| `refactoring/rope_tools.py`, gitignore matcher | third-party code; runs without a matcher |
| same, three `RopeOutcome("failed", ...)` handlers | rope can raise anything |
| `probe.py`, `_importable` | a parent package can raise anything on import |

`probe.py`, `_locate`: write `# noqa: S112, BLE001  # nothing to locate`.

Handlers that end in `raise ... from exc` get no `noqa`; only their pylint
comment is removed.

## WHAT: remaining `# pylint: disable=` comments

Remove all of them except the three `redefined-builtin` ones
(`code_checker_pytest/models.py` on `class Warning`,
`code_checker_pytest/__init__.py`, `code_checker_pytest/parsers.py`). This
includes the `import-error,import-outside-toplevel` comments in `jedi_tools.py`
and `rope_tools.py` and `no-name-in-module` in `main.py`. Search `src` and
`tests` for `pylint: disable` to find them. The string in
`code_checker_pylint/reporting.py` that mentions `W0718` is not a comment.

## WHAT: `RUF100`

Remove the unneeded `noqa` comments in `log_utils.py`, `utils/file_utils.py`,
`utils/subprocess_runner.py`, `utils/text_limit.py`, `utils/tool_wrapper.py`,
`utils/user_app_data.py` and `tests/test_refactoring/test_rope_tools.py`.

## HOW: `pyproject.toml`

- `[tool.ruff.lint] select`: add `"BLE001"` and `"RUF100"`.
- pylint `disable`, comment at `W0718`:
  `# broad-exception-caught — owned by ruff BLE001`.
