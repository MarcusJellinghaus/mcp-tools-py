# Issue #368: simplify the most complex functions

Refactoring only: **no change of behaviour** (reply texts, error precedence, log
records and saved coverage data stay the same). Split by responsibility; the
ruff `C901` number is a signal, not a target.

## Architectural / design changes

1. **One owner for a coverage run.** New module `code_checker_pytest/coverage_run.py`.
   Its context manager `coverage_session` owns temp folder, coverage arguments,
   `fail_under`, start, report reading, finish and clean-up. `run_pytest_check`
   and the toolkit's `_run_test` both use it; runs without coverage use
   `contextlib.nullcontext()`.
2. **`FinishedRun` renders itself.** It gains `fail_under`, `has_coverage_data`
   and `digest()`. Notes stay outside `digest()`: each caller adds them by its
   own rule.
3. **Reply building is a function.** `build_pytest_reply(...) -> str` in
   `pytest_tool.py`. The tool function checks, prepares, runs, builds, logs and
   decides between return and `ToolFailure`.
4. **Three small extractions** in `sanitize_extra_args` (plus `has_path_args`
   as a property), `run_mypy_check` and `format_coverage_digest`.

No `.importlinter` or `tach.toml` change is needed.

## Files

Created:

- `src/mcp_tools_py/code_checker_pytest/coverage_run.py`
- `tests/test_code_checker_pytest/test_coverage_run.py`
- `tests/test_pytest_tool_reply.py`

Modified, source:

- `src/mcp_tools_py/code_checker_pytest/coverage_store.py`
- `src/mcp_tools_py/code_checker_pytest/coverage.py`
- `src/mcp_tools_py/code_checker_pytest/utils.py`
- `src/mcp_tools_py/code_checker_pytest/models.py`
- `src/mcp_tools_py/code_checker_mypy/runners.py`
- `src/mcp_tools_py/checker_tools/pytest_tool.py`
- `src/mcp_tools_py/toolkit.py`
- `docs/architecture/architecture.md`

Modified, tests:

- `tests/test_server_params.py`
- `tests/test_is_error/test_pytest_rows.py`
- `tests/test_code_checker_pytest/test_output_budget.py`
- `tests/test_code_checker_pytest/test_extra_args.py`
- `tests/test_code_checker_pytest/test_coverage_store.py`
- `tests/test_toolkit_test.py`
- `tests/test_toolkit_test_errors.py`
- `tests/test_toolkit_workers.py`
- `tests/test_toolkit_saved_coverage.py`

## Steps

| Step | Content |
|---|---|
| [1](step_1.md) | `coverage_session`, `FinishedRun` additions, MCP tool uses them |
| [2](step_2.md) | Toolkit uses the session |
| [3](step_3.md) | `build_pytest_reply` |
| [4](step_4.md) | `sanitize_extra_args` |
| [5](step_5.md) | `run_mypy_check` timeout message |
| [6](step_6.md) | `format_coverage_digest` module lines; integration test run |

Steps 4-6 are independent of each other and of steps 1-3.

## Not in scope

Merging the ruff check/fix tools, a common runner for all checkers, a separate
tool for `use_last_coverage_run`, splitting `toolkit.py`.
