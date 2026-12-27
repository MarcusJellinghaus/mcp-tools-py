# Summary — #365 run_pylint_check reports "No issues found" when pylint could not run

## Problem

`get_pylint_results` never looks at the exit code or stderr when stdout holds no
messages. Empty stdout parses to `[]`, so a pylint run that could not start
(unknown option, bad option value, missing `--rcfile`, crashing `init-hook`,
crash with several jobs, `--output=FILE`) reads as "No issues found" in
`run_pylint_check` and as `ok` in the toolkit's `check@full`.

## Design change

One check in `get_pylint_results`, before parsing (the parser stays unaware of
exit code and stderr):

- **Could not run** ⇔ stdout is empty/whitespace (any exit code, also 0) **or**
  `return_code & 32` (pylint's usage-error bit).
- A valid JSON array without bit 32 is a result, as today: findings, `F0001`/
  `F0002` fatal messages, `[]` with `--fail-under` exit 1, `E0001` with exit 2.
- Error text:
  - `pylint could not run (exit N): <detail>`, where `<detail>` is stripped
    stderr, or stripped stdout when stderr is empty (e.g. "No files to lint").
    Longer than `MAX_STDERR_IN_ERROR` → keep the **end** with a plain tail
    slice (`"..." + detail[-MAX_STDERR_IN_ERROR:]`): a traceback names its
    cause in the last line. Not `bound_text`, which caps each line keeping
    its start and can drop the last line.
  - Both empty → `pylint printed nothing (exit N); an argument in extra_args
    probably redirected the output (e.g. --output=FILE).`
- The error result keeps `workers_note`.
- `check_tool_missing_error` stays in the `execution_error` branch and is also
  called inside the could-not-run block. It never runs on a valid JSON result
  without bit 32, so findings are not replaced by "pylint is not installed"
  when stderr mentions e.g. `No module named pylint_django`.

No other module changes. `get_pylint_prompt` already turns `PylintResult.error`
into "Pylint analysis failed: …" for the MCP tool, and the toolkit's
`_run_pylint` already maps `error` to status `error` (one-line summary, full
text in `raw`). The error stays text; #360 later turns it into `isError`.

KISS choices: no new helper functions, no new modules, no parser change, no
docstring edits (the existing wording "pylint execution failed" / "pylint
itself errored" still holds).

## Files

Modified:
- `src/mcp_tools_py/code_checker_pylint/runners.py` — the check, with the
  tool-missing check inside it.
- `tests/test_code_checker_pylint_main.py` — syntax-error test asserts `E0001`
  and no error; real run of clean code with `--fail-under=11`.
- `tests/test_checker_tools_pylint.py` — real `run_pylint_check` run with an
  unknown option.
- `tests/test_toolkit_check_pylint.py` — real toolkit pylint run with a bad
  `max-line-length` in `pyproject.toml`.
- `docs/upgrade-notes.md` — new entry.

Created:
- `tests/test_code_checker_pylint/test_runner_could_not_run.py` — table-driven
  test of the check with a mocked `execute_command`.

## Steps

1. Runner check + tests + upgrade-notes entry (one commit).
