# Step 1 — `check_code_with_pytest` returns `timed_out`

## LLM prompt

Read `pr_info/steps/summary.md` for context, then implement this step
(`pr_info/steps/step_1.md`) only. Write the tests first, then the code. Run
`run_pylint_check`, `run_pytest_check(markers=["not integration"])` and `run_mypy_check`;
all must pass. Run `run_format_code`, then commit with one commit for this step.

## WHERE

- `src/mcp_tools_py/code_checker_pytest/runners.py` — `check_code_with_pytest`
- `tests/test_code_checker_pytest/test_runners.py` — existing class holding
  `test_timeout`, `test_execution_error`, `test_success_path` (around lines 186–230)

## WHAT

No new function. `check_code_with_pytest(...) -> dict[str, Any]` gets one more key on
**every** return:

- `"timed_out": bool` — `True` only when the pytest run hit `timeout_seconds`.

## HOW

- Success return dict: add `"timed_out": False`.
- `except Exception as e` return dict: add `"timed_out": isinstance(e, TimeoutError)`.
  `run_tests` raises `TimeoutError` exactly when `subprocess_result.timed_out` is set.
- Docstring `Returns:` list: add
  `- timed_out: True when pytest hit timeout_seconds, else False; present on every return`.
- Nothing else changes (`exit_code` stays `None` for timeouts and execution errors).

## Tests (write first)

In `tests/test_code_checker_pytest/test_runners.py`, extend the existing tests:

- `test_timeout`: `assert result["timed_out"] is True`
- `test_execution_error`: `assert result["timed_out"] is False`
- `test_success_path`: `assert result["timed_out"] is False`

## DATA

```python
{..., "timed_out": False}            # success, usage errors, no tests found, ...
{..., "timed_out": True}             # TimeoutError from run_tests
```
