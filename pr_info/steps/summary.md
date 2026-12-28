# Summary — #360: report checks that could not run as MCP errors (`isError`)

## Goal

A client can tell "the check ran and found problems" from "the check could not run"
without reading the text. Every one of the 19 tools follows one rule:

- **`isError: false`** — the tool worked: findings, failing tests, collection errors,
  files it could not parse, empty results ("No symbols found").
- **`isError: true`** — tool missing, timeout, crash, unreadable output, invalid
  argument, wrong configuration, a path the caller named that does not exist, a
  refactoring not carried out, changes only partly applied, busy lock, and a
  `coverage=True` run that passed (or ran `--collect-only`) without coverage data.

The full table is in issue #360; the steps below implement it row by row.

## Design rule (KISS)

**Raise `ToolFailure` where the failure is detected, unless that code is shared with
`PythonToolkit`.**

- Helpers only the MCP tools call raise `ToolFailure(<current text>)` themselves:
  `get_pylint_prompt`, `get_mypy_prompt`, `run_ruff_check_impl`, `run_ruff_fix_impl`,
  `run_lint_imports_check_impl`, `format_last_run`, the jedi tools, the public rope
  functions, `_get_library_source`. No new return types for them.
- Code the toolkit shares (`resolve_*`, `validate_steps`, `get_pylint_results`,
  `run_mypy_check`, `run_bandit_check_impl`, `run_deptry_check_impl`,
  `run_vulture_check`, `run_tach_check`, `lint_imports_report`,
  `check_code_with_pytest`, `finish_coverage_run`, the formatter runners,
  `parse_ruff_json_output`, `format_tach_report`) never raises. Where the tool cannot
  see the failure today, the result gets **one small field**, ignored by the toolkit,
  so the toolkit's *status* does not change.
- Messages keep their current text.

## Architectural / design changes

1. **Errors reach the client as `ToolError`.** `GuardedMCP` registers every tool through
   the shared `wrap_tool(..., error_class=ToolError, expected=(Exception,),
   max_error_chars=GUARD_CHARS)`. `server.py` passes FastMCP's `ToolError` in
   (`GuardedMCP(mcp, error_class=ToolError)`), so `utils` keeps no `mcp` import and the
   lazy FastMCP import stays.
2. **Error messages are bounded like replies.** In the worker thread, a `ToolFailure`
   message goes through `guard_output` (head and tail kept, `GUARD_HINT` added) before
   `wrap_tool` sees it; `max_error_chars` stays as the last limit.
3. **Busy is an error.** A call that waits longer than `LOCK_WAIT_SECONDS` raises
   `ToolFailure(<busy text>)`.
4. **Two new shims** over mcp-coder-utils: `utils/tool_wrapper.py` (`ToolFailure`,
   `wrap_tool`) and `utils/text_limit.py` (`bound_text`). Six shim modules in total.
5. **`report_budget.bound_text` becomes a thin wrapper** of the shared `bound_text` with
   this repo's defaults (`line_chars=LINE_CHARS`); call sites are unchanged.
   `guard_output` uses `GUARD_LINE_CHARS = LINE_CHARS + 40`, so a line a tool has
   already shortened (500 chars plus its `[line truncated: N chars]` marker) is not
   shortened again and gets no "Output was cut" hint.
6. **One shared path check**, `utils/target_paths.py::check_named_paths`, for paths the
   caller names (`target_directories`, and `coverage_source` with `coverage=True`).
   It runs after the "tool installed" check.
7. **pytest decision in one pure helper**: `verdict.py::run_is_tool_error`.
8. **Small result fields** where shared code cannot tell failure from success:
   `FormatterResult.failure`, `LintImportsReport.failed`, `VultureResult.return_code`.
9. **Rope child returns a typed status** (`done` / `refused` / `failed`) instead of the
   parent matching `"Error…"` texts (#375 builds on it).
10. **`search_library_files` raises** instead of returning `{"error": …}`;
    `probe.py source` exits 3 when it cannot deliver source.

Unchanged: `@log_function_call` on the tools; `guard_output` limits, threads and locks;
`pyproject.toml` (mcp-coder-utils has no minimum and is installed from GitHub).

## Behaviour changes for users (documented in `docs/upgrade-notes.md`)

- Every "could not run" reply now arrives with `isError: true` (text prefixed by
  FastMCP's `Error executing tool <name>: `).
- `search_library_files` errors are MCP errors, no longer `{"error": …}`.
- `coverage_source` with `coverage=True` must name existing folders; package names
  such as `["pkg"]` are refused.
- A named `target_directories` entry that does not exist, an empty list, or an empty
  string is refused by every tool.
- `move_module` reports a file it did not move as an error.

## Files created

| File | Purpose |
|---|---|
| `src/mcp_tools_py/utils/text_limit.py` | shim: `bound_text` |
| `src/mcp_tools_py/utils/tool_wrapper.py` | shim: `ToolFailure`, `wrap_tool` |
| `src/mcp_tools_py/utils/target_paths.py` | `check_named_paths` |
| `tests/test_is_error/__init__.py` | package for client-session tests |
| `tests/test_is_error/_session.py` | `call_tool` helper: real client session, returns `(is_error, text)` |
| `tests/test_is_error/test_wrapper_rows.py` | busy, sleep, long message, unexpected exception |
| `tests/test_is_error/test_check_rows.py` | pylint, mypy, bandit, deptry, vulture, ruff check rows |
| `tests/test_is_error/test_lint_tach_rows.py` | lint-imports, tach rows |
| `tests/test_is_error/test_pytest_rows.py` | pytest and coverage rows |
| `tests/test_is_error/test_formatter_rows.py` | `run_format_code`, `run_ruff_fix` rows |
| `tests/test_is_error/test_refactoring_rows.py` | rope and jedi rows |
| `tests/test_is_error/test_library_rows.py` | `get_library_source`, `search_library_files` rows |
| `tests/test_target_paths.py` | unit tests for `check_named_paths` |
| `tests/test_code_checker_pytest/test_verdict_tool_error.py` | unit tests for `run_is_tool_error` |

## Files modified

| Area | Files |
|---|---|
| Wrapper and guard | `utils/mcp_protocols.py`, `utils/report_budget.py`, `server.py`, `utility_tools.py` |
| Contracts and shim docs | `.importlinter`, `.claude/CLAUDE.md` (shim table) |
| Check tools | `checker_tools/{pylint,mypy,bandit,deptry,vulture,ruff_check,lint_imports,tach,pytest,ruff_fix}_tool.py` |
| Check helpers | `code_checker_pylint/reporting.py`, `code_checker_mypy/reporting.py`, `code_checker_ruff/runners.py`, `code_checker_vulture/runners.py`, `code_checker_lint_imports/runners.py` |
| pytest | `code_checker_pytest/verdict.py`, `code_checker_pytest/coverage_store.py` |
| Formatters | `formatter/models.py`, `formatter/black_runner.py`, `formatter/isort_runner.py`, `formatter/ruff_runner.py`, `formatter/formatter_tools.py` |
| Refactoring | `refactoring/rope_tools.py`, `refactoring/rope_cli.py`, `refactoring/jedi_tools.py`, `refactoring/__init__.py` (docstrings) |
| Library tools | `inspect_library.py`, `library_search.py`, `utils/target_scripts/probe.py` |
| Docs | `docs/architecture/output-conventions.md`, `docs/architecture/architecture.md`, `docs/upgrade-notes.md`, `INSTALL.md` and `tests/mcp_tools_py_manual/TEST_PLAN.md` where they describe busy or error replies |
| Existing tests | updated per step (string assertions → `pytest.raises(ToolFailure)` for tools registered on a mock, `ToolError` / `isError` through `ToolServer`; fixtures create the folders they name) |

## Test conventions for this PR

- Tools registered directly on a mock (`tests/_tool_capture.py`) raise `ToolFailure`;
  tools built through `ToolServer` / `GuardedMCP` raise `ToolError` (or give
  `isError: true` in a client session).
- New tests go into new files: `toolkit.py`, `tests/test_checker_tools.py`,
  `test_pythonpath_bridge.py` and `tests/test_code_checker/test_runners.py` are close to
  the 750-line limit.
- Client-session rows use `tests/test_is_error/_session.py::call_tool`. Rows may patch a
  runner to produce a timeout or crash; rows whose outcome depends on how a real tool
  classifies its own output run the real tool on a tiny `tmp_path` project.

## Steps

1. Text-limit shim, `bound_text` wrapper, guard line allowance
2. Tool-wrapper shim, `GuardedMCP` raises `ToolError`, busy and `sleep` errors
3. Path check helper; pylint and mypy tools
4. bandit, deptry, vulture and ruff check tools
5. lint-imports and tach tools
6. pytest tool
7. `run_format_code`
8. `run_ruff_fix`
9. Rope tools (`move_symbol`, `rename_symbol`, `move_module`)
10. Jedi tools (`list_symbols`, `find_references`)
11. Library tools (`get_library_source`, `search_library_files`)
12. Documentation
