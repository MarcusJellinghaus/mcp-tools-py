# Step 3: the reply as a function

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_3.md`, then implement
> step 3 only. Write the test first. This is a refactoring: behaviour must not
> change.

## WHERE

- `src/mcp_tools_py/checker_tools/pytest_tool.py` (module level)
- `docs/architecture/architecture.md` (call flow of `run_pytest_check`)
- New: `tests/test_pytest_tool_reply.py`

## WHAT

```python
def build_pytest_reply(
    checker_tools: "CheckerTools",
    run: PytestRun,
    sanitized: SanitizedArgs,
    effective: EffectiveConfig,
    finished: FinishedRun | None,
    max_modules: int,
) -> str: ...
```

## ALGORITHM

```
digest (with no_report_message / notes) and cut it to half the budget
result = checker_tools._format_pytest_result_with_details(remaining budget)
append report_tail
prepend notes: workers, addopts, marker, flags, test paths, sanitize
append digest
return result
```

Move the code as it is; do not reorder or rewrite it.

## HOW

- The tool function calls it after the `with` block, then logs, then decides
  with `run_is_tool_error` whether to return the reply or raise `ToolFailure`.
- Stays in the tool function: `workers_note` (set directly after the pytest
  call), the serial-run `effective` adjustment (before building), logging (the
  `pytest_tool` logger, before raising), and `except ToolFailure: raise` ahead of
  the broad `except`.
- `build_pytest_reply`, `report_tail` and `DIGEST_HINT` stay in this module.
- Call the formatter through `checker_tools` at call time, so a patch on the
  class still applies.
- Docs: the runtime diagram shows `coverage_session` (coverage runs only) and
  `build_pytest_reply`.

## DATA

Returns the complete reply text.

## TESTS

`tests/test_pytest_tool_reply.py`: one test of `build_pytest_reply` with a
`MagicMock` `checker_tools`, a run with a `workers_note` and a `FinishedRun`
without data but with a note. Assert the order: workers note, result, no-report
message, finished note. The existing reply tests cover the rest.

Integration: `tests/test_pytest_tool_coverage.py`, `tests/test_pytest_tool_combine.py`,
`tests/test_pytest_tool_reuse.py`.
