# #330 — check@* / test@*: name the tool and the timeout setting in error summaries

## Goal

Every `error` (and `test@*` `skipped`) summary that PythonToolkit returns is
**one line**, **names its tool**, and — on a timeout — **names the limit and
the setting it came from** (or the default). Multi-line details move to
`ActionResult.raw`. Runner strings and direct MCP tool output stay unchanged.

Target example:

```
check@standard: mypy found no issues.; pylint timed out after 300 s (pylint-timeout = 300 in pyproject.toml [tool.mcp-tools-py]; check default 600 s)
```

## Wording rules (used by every step)

| Case | Summary part |
|------|--------------|
| Timeout | `<label> timed out after N s (<source>)` |
| Other error | `<label>: <one-line error>` — no prefix when the text already starts with the label (case-insensitive) |
| pytest error/skipped | headline first, then notes, joined with `"; "` |
| unattended group | label `pytest (group <name>)` |
| marker read | label `pytest (marker read)` |

`<source>`:
- a pyproject key won → `<key> = N in pyproject.toml [tool.mcp-tools-py]; <default label>`
- else → `<default label>`

Default labels: `check default 600 s` (mypy/pylint in `check@*`),
`default 120 s` (other check tools), `test default 1800 s` (pytest at
standard/unattended/full), `pytest default 300 s` (pytest at quick, and verify).

Advice that never appears in a toolkit summary: mypy's "Retry with a larger
timeout_seconds", `PROBLEMS_HINT`, `XDIST_HINT`, "Pass coverage_source
explicitly.", "Pass target_directories explicitly." (they may remain in `raw`).

## Architectural / design changes

1. **Timeout source; resolvers keep returning `int`.** `get_check_timeout` keeps returning
   `int` (≈25 callers untouched). A new `configured_timeout(project_dir, tool)`
   in `project_config` returns the text of the pyproject key that won, or
   `None`; both functions share one private lookup so the precedence is written
   once. The toolkit's own defaults get their own slot (issue decisions 4
   and 13): a new last field `ToolContext.toolkit_default_timeout: int | None
   = None`, consulted by `resolve_timeout` only when `check_timeout`
   (`--check-timeout`) is `None`. Precedence stays explicit → `<tool>-timeout`
   → `check-timeout` → `--check-timeout` → toolkit default → built-in default.
   `_run_check` sets it to `_LONG_CHECK_TIMEOUT` (600 s) for mypy/pylint and
   `_run_test` to `_LONG_TEST_TIMEOUT` (1800 s) instead of overloading
   `check_timeout`, so the default label comes from
   `toolkit_default_timeout`, never from `check_timeout`. One helper
   `timeout_text(context, tool)` in `toolkit_checks` renders
   `timed out after N s (<source>)` for every caller.
2. **Timeout detection by flag, never by text.** `timed_out: bool = False` is
   appended (last field, defaulted) to `MypyResult`, `PylintResult`,
   `BanditResult`, `DeptryResult`, `VultureResult`, `TachResult`.
   lint-imports gets an inner `lint_imports_report(...) -> LintImportsReport`
   (report text + `timed_out`); the public `run_lint_imports_check_impl` still
   returns the string.
3. **One normalisation point for `check@*`.** `_run_check` passes every
   per-tool result through `_name_error(tool, result)`: one line, `<tool>: `
   prefix unless already named, multi-line original kept in `raw` when `raw`
   is empty. Each `_run_<tool>` adds only a timeout branch that returns
   `_timed_out(context, tool, details)`. The mypy-only `MYPY_EXIT_PREFIX`
   collapse becomes redundant and is removed.
4. **pytest error details as data (decision 21).** `run_tests` computes the
   stdout/stderr detail once and attaches it to the raised exception;
   `check_code_with_pytest` returns new keys `error_message` (exception text
   without the appended detail) and `stderr` (full stderr, so its last line
   is the real last line). No `stdout` key: the stdout snippet reaches `raw`
   through `format_error_text`'s problems. The exception text — and so
   `run_pytest_check` output — is unchanged.
5. **pytest summaries built in the toolkit.** `pytest_action_result(result,
   context, label="pytest")` builds one-line error/skipped headlines and puts
   `format_error_text` / problems / `Command:` / snippets in `raw`.
   `_run_test` and `run_unattended` join headline + notes with `"; "`.
   `ok`/`findings` summaries keep their current shape.
6. **Marker read returns an `ActionResult` on failure.** `_registered_markers`
   returns `list[str] | ActionResult`; `summary` is the one-line toolkit text,
   `raw` is today's message, which `verify` keeps showing.

## Files

Modified (source):
- `src/mcp_tools_py/utils/project_config.py` — `configured_timeout`, shared lookup, `hint` flag on source-dir resolvers
- `src/mcp_tools_py/utils/tool_context.py` — `toolkit_default_timeout` field, used by `resolve_timeout`
- `src/mcp_tools_py/code_checker_mypy/models.py`, `code_checker_pylint/models.py`, `code_checker_bandit/models.py` — `timed_out`
- `src/mcp_tools_py/code_checker_mypy/runners.py`, `code_checker_pylint/runners.py`, `code_checker_bandit/runners.py`, `code_checker_deptry/runners.py`, `code_checker_vulture/runners.py`, `code_checker_tach/runners.py` — set `timed_out`
- `src/mcp_tools_py/code_checker_lint_imports/runners.py` — `LintImportsReport`, `lint_imports_report`
- `src/mcp_tools_py/code_checker_pytest/runners.py` — detail attrs, new result keys
- `src/mcp_tools_py/toolkit_checks.py` — `timeout_text`, `_named`, `_timed_out`, `_name_error`, runner timeout branches, lint-imports state line
- `src/mcp_tools_py/toolkit_pytest.py` — `pytest_action_result` headlines, `collect_marks` timeout source, `run_unattended` shape
- `src/mcp_tools_py/toolkit.py` — `_run_test` join, `_registered_markers` return type, verify

Modified (tests): `tests/test_project_config.py`, `tests/test_tool_context.py`,
`tests/test_toolkit_check.py`,
`tests/test_toolkit_check_mypy.py`, `tests/test_toolkit_check_tach.py`,
`tests/test_toolkit_check_vulture.py`, `tests/test_toolkit_test.py`,
`tests/test_toolkit_workers.py`, `tests/test_toolkit_markers.py`,
`tests/test_toolkit_unattended.py`, `tests/test_toolkit_verify.py`,
`tests/test_code_checker_mypy/test_runners.py`,
`tests/test_code_checker_bandit/test_runners.py`,
`tests/test_code_checker_deptry/test_runners.py`,
`tests/test_code_checker_vulture/test_runners.py`,
`tests/test_code_checker_tach/test_runners.py`,
`tests/test_code_checker_lint_imports/test_runners.py`,
`tests/test_code_checker/test_runners.py` (or the pylint runner tests' current home),
`tests/test_code_checker_pytest/test_runners.py`.

Modified (docs): `docs/upgrade-notes.md`, `docs/pyproject-configuration.md`.

No new modules or folders.

## Steps

1. Timeout source: `configured_timeout`, `ToolContext.toolkit_default_timeout`, `timeout_text`
2. `timed_out` flag on six runner result models
3. lint-imports structured report
4. `check@*` error summaries
5. pytest runner returns error details as keys
6. `test@quick/standard/full` error and skipped summaries
7. Marker reads (`_registered_markers`, `collect_marks`)
8. `test@unattended` error and skipped summaries
9. Docs and upgrade note
