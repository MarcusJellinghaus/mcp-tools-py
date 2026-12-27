# Step 1 — Report "pylint could not run" as an error

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_1.md`) with TDD: write the tests below first, see them
fail, then change `get_pylint_results` and add the upgrade-notes entry. One
commit: tests + implementation + `docs/upgrade-notes.md`, checks passing.

## WHERE

- `src/mcp_tools_py/code_checker_pylint/runners.py` — `get_pylint_results`
- New: `tests/test_code_checker_pylint/test_runner_could_not_run.py`
- `tests/test_code_checker_pylint_main.py`
- `tests/test_checker_tools_pylint.py`
- `tests/test_toolkit_check_pylint.py`
- `docs/upgrade-notes.md` — new entry (see below)

## WHAT

No new functions. `get_pylint_results(...) -> PylintResult` keeps its signature.
Import `MAX_STDERR_IN_ERROR` from `mcp_tools_py.utils.subprocess_runner` (the
shim; never `mcp_coder_utils` directly). The detail is cut with a plain tail
slice, not `bound_text`: `bound_text` caps each line at 500 characters keeping
its start, and can drop the last line entirely.

## HOW

1. `check_tool_missing_error(stderr, "pylint", python_executable)` stays in the
   `execution_error` branch, unchanged, and is also called inside the new
   could-not-run block (first, before building the could-not-run text). It is
   NOT run for every result: a valid JSON array without bit 32 is always a
   result, even when stderr mentions e.g. `No module named pylint_django`. On a
   hit return `PylintResult(return_code, [], error=tool_error,
   workers_note=workers_note)`.
2. Insert the could-not-run block after the debug log and before
   `parse_pylint_json_output`. Inline, about 12 lines.
3. `docs/upgrade-notes.md`: new section at the top, directly after the
   `Behaviour changes to check when upgrading. Newest first.` intro and its
   `---`, followed by its own `---` separator, in the style of the existing
   entries. Heading: `## pylint: "could not run" is an error, not "no issues"
   (#365)`. Content (short, plain):
   - When pylint could not run — empty stdout (any exit code) or exit-code
     bit 32 (usage error) — `run_pylint_check` replies `Pylint analysis
     failed: pylint could not run (exit N): <stderr or stdout, end kept>`
     instead of "No issues found". With no output at all, the text says an
     argument in `extra_args` probably redirected the output (e.g.
     `--output=FILE`).
   - `check@full` changes from `ok` to `error` for repos whose pylint config
     is broken (e.g. `max-line-length = "abc"` or a raising `init-hook` in
     `[tool.pylint]`). Fix the config.
   - Runs whose JSON holds findings, including fatal `F0001`/`F0002` and
     syntax errors (`E0001`), and clean runs with `--fail-under` are
     unchanged.

## ALGORITHM

```
stdout, stderr, rc = result.stdout or "", result.stderr or "", result.return_code
if not stdout.strip() or rc & 32:
    tool_error = check_tool_missing_error(stderr, "pylint", python_executable)
    if tool_error:
        return PylintResult(rc, [], error=tool_error, workers_note=workers_note)
    detail = stderr.strip() or stdout.strip()
    if len(detail) > MAX_STDERR_IN_ERROR:
        detail = "..." + detail[-MAX_STDERR_IN_ERROR:]
    error = f"pylint could not run (exit {rc}): {detail}" if detail else
            f"pylint printed nothing (exit {rc}); an argument in extra_args probably redirected the output (e.g. --output=FILE)."
    return PylintResult(rc, [], error=error, raw_output=stdout or None, workers_note=workers_note)
```

## DATA

`PylintResult(return_code=rc, messages=[], error=<text above>,
raw_output=stdout or None, workers_note=workers_note)`. Unchanged for every run
whose stdout is a JSON array and whose exit code lacks bit 32.

## TESTS

New `tests/test_code_checker_pylint/test_runner_could_not_run.py`, patching
`mcp_tools_py.code_checker_pylint.runners.execute_command` with
`tests.conftest.make_command_result`, `project_dir="."`,
`target_directories=["src"]` (as `tests/test_error_transparency.py` does).
One parametrized test, rows `(return_code, stdout, stderr) → expected`:

| rc | stdout | stderr | expected |
|----|--------|--------|----------|
| 32 | `""` | `"usage: ... no such option: --no-such-option"` | error starts `pylint could not run (exit 32):`, contains the stderr |
| 32 | `"[]"` | `"bad option"` | error (bit 32 wins over JSON) |
| 0 | `""` | `""` | error contains `exit 0` and `extra_args probably redirected` |
| 4 | `""` | `""` | error contains `exit 4` and the hint |
| 32 | `"No files to lint"` | `""` | error contains `No files to lint` |
| 1 | `""` | `"Traceback...\n" + "x" * 2*MAX + "\nRuntimeError: boom"` | error ends with `RuntimeError: boom`, contains `: ...` (the truncation marker), not `Traceback` |
| 1 | `""` | one line: `"a" * 2*MAX + "END_OF_LINE"` (no newline) | error ends with `END_OF_LINE`, contains `...` |
| 1 | `"[]"` | `""` | no error, no messages |
| 4 | one W0611 entry as JSON | `""` | no error, one message |
| 1 | one F0001 entry as JSON | `""` | no error, message id `F0001` |
| 4 | one W0611 entry as JSON | `"No module named pylint_django"` | no error, one message (tool-missing check not run on a JSON result) |

Plus two small tests in the same file:
- `stderr="No module named pylint"`, empty stdout, no `execution_error` →
  error contains `pylint is not installed`.
- An error row's result keeps `workers_note`: patch
  `mcp_tools_py.code_checker_pylint.runners.resolve_pylint_jobs` to return
  `(None, "workers: NOTE")` and assert `result.workers_note == "workers: NOTE"`.

Real runs (pylint from `sys.executable`):
- `tests/test_code_checker_pylint_main.py`:
  - `test_get_pylint_results_pylint_error` (syntax error): restore the
    assertions — `result.error is None`, a message with id `E0001`.
  - New: clean module, `extra_args=["--disable=C0114,C0116",
    "--fail-under=11"]` → `return_code != 0`, no messages, `error is None`.
- `tests/test_checker_tools_pylint.py`: new test. Build
  `ToolContext(project_dir=tmp_path, environment=PythonEnvironment.resolve())`
  (as `_timeout_context` in `tests/test_toolkit_check_errors.py`), write
  `tmp_path/"src"/"mod.py"`, capture `run_pylint_check` with `_capture_tool`,
  call it with `extra_args=["--no-such-option"]` → reply contains
  `Pylint analysis failed` and `no-such-option`, not `No issues found`.
- `tests/test_toolkit_check_pylint.py`: new test. `_write_check_project(tmp_path,
  _CLEAN_SRC)`, write `pyproject.toml` with
  `[tool.pylint.format]\nmax-line-length = "abc"\n`, call
  `toolkit_checks._run_pylint(context, "full")` with the same real
  `ToolContext` → `status == "error"`, summary contains `could not run`.

If a real run shows pylint behaving differently from the issue (e.g. the bad
`max-line-length` still prints a JSON array without bit 32), write one line
to `pr_info/.blocked.txt` and stop.

Slow or integration tests exercising this step: none (the real runs above are
unit tests that start pylint locally; no `integration` marker).
