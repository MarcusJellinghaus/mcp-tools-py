# Step 4: Docs for the typed pytest run result

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_4.md`). Docs only. Commit once.

## WHERE

- `docs/architecture/architecture.md`
- `docs/upgrade-notes.md`

## WHAT

`architecture.md`:

- "Architecture Patterns": delete the line
  "**Adapter Pattern**: `ProcessResult` bridges `CommandResult` to
  `subprocess.CompletedProcess`".
- `code_checker_pytest` bullet in the building block view: replace
  "`ProcessResult` adapter" by "`PytestRun` (`verdict.py`): the one typed
  result of a run — the verdict, pytest's exit code, the report or a
  `RunFailure` (`timeout`, `no_tests`, `error`), and the notes". Search the
  file for other mentions of `ProcessResult` or the result dict of
  `check_code_with_pytest` and update them the same way.

`upgrade-notes.md`: a new entry at the top, below "Newest first." and the
first `---`, in the style of the existing entries:

```markdown
## pytest: a failed run is no longer reported as "no tests" (#374)

- `PythonToolkit` `test` reports `skipped` only when pytest found no tests
  (exit 5). A failed run whose output, `pytest.exit` message or project path
  contains "No Tests Found" is now `error`. In `test@unattended`, such a group
  stops the later groups, as every `error` does.
- The error log records "Pytest execution failed" and "Pytest code check
  failed" carry the failure kind in `error_type` (`timeout`, `no_tests`,
  `error`) instead of an exception class name. Messages, levels and order are
  unchanged.
- `run_pytest_check` replies are unchanged.

---
```

## ALGORITHM

None.

## DATA

None.

## TESTS

- None to write or change (docs only).
- Slow or integration tests exercising this step: none.
