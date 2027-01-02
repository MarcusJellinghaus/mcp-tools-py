# Step 5: mypy timeout message

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_5.md`, then implement
> step 5 only. This is a refactoring: the message must stay identical.

## WHERE

`src/mcp_tools_py/code_checker_mypy/runners.py`

## WHAT

```python
def _timeout_message(
    command: list[str],
    project_dir: str,
    python_executable: str,
    cache_dir: str | None,
    timeout_seconds: int,
) -> str: ...
```

## ALGORITHM

```
resolve the cache dir and build the cache line (unresolved / certain / assumed)
join the existing message lines with "\n"
```

## HOW

`run_mypy_check` keeps the `if result.timed_out:` branch and returns
`MypyResult(return_code=1, messages=[], error=_timeout_message(...), timed_out=True)`.
Leave the rest of the function as it is (a complexity of about 16 is accepted).

## DATA

The multi-line error string.

## TESTS

No new test: the timeout tests in `tests/test_code_checker_mypy/test_runners.py`
cover the message. If they don't assert the cache line, add one assertion before
moving the code.

Integration: none.
