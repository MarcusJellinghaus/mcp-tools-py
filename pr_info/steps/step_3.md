# Step 3: Extract `_build_command` and `_build_env` from `run_tests`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_3.md`). Pure extraction: no behaviour change, no new
tests. Commit once when the checks pass.

## WHERE

- `src/mcp_tools_py/code_checker_pytest/runners.py`

## WHAT

```python
def _build_command(
    project_dir: str, test_folder: str | None, python_executable: str,
    markers: list[str] | None, verbosity: int, extra_args: list[str] | None,
    report_file_arg: str, skip_default_test_folder: bool,
) -> list[str]: ...          # today's command building, same order

def _build_env(env_vars: dict[str, str] | None, venv_bin: str | None) -> dict[str, str]: ...
                             # env_vars + PYTEST_SUBPROCESS_DEPTH + PATH prefix
```

`run_tests` calls both inside its existing outer `try` (the one whose
`finally` removes the temporary folder), at the place where the inline code
stood today. Everything else in `run_tests` — the exceptions, the attributes,
`ProcessResult`, the logs — stays unchanged.

## HOW

- Move the command-building block (python, `-m pytest`, verbosity flag,
  markers joined with " and ", `--rootdir`, `--json-report`,
  `report_file_arg`, test paths from `resolve_test_paths` unless
  `skip_default_test_folder`, then `extra_args`) into `_build_command`.
- Move the env block (copy of `env_vars`, `PYTEST_SUBPROCESS_DEPTH` + 1,
  `PATH` prefixed with `venv_bin`) into `_build_env`.
- `resolve_test_paths` stays imported in `runners.py` under that name (tests
  patch it there).

## ALGORITHM

None — moved code, same order.

## DATA

Unchanged.

## TESTS

- None to write or change: the existing tests of `run_tests` cover the
  command and the environment (`tests/test_code_checker/test_runners.py`,
  `tests/test_code_checker_pytest/test_runners.py`,
  `tests/test_code_checker_pytest/test_test_paths_runner.py`,
  `tests/test_code_checker_pytest/test_workers_runner.py`). They must pass
  unchanged.
- Slow or integration tests exercising this step: none.
