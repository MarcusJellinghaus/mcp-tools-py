# Step 2 — `timed_out` flag on six runner result models

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`.
> Write the tests first, then the code. Runner `error` strings must not
> change. One commit.

## WHERE

- `src/mcp_tools_py/code_checker_mypy/models.py` + `runners.py`
- `src/mcp_tools_py/code_checker_pylint/models.py` + `runners.py`
- `src/mcp_tools_py/code_checker_bandit/models.py` + `runners.py`
- `src/mcp_tools_py/code_checker_deptry/runners.py` (model lives there)
- `src/mcp_tools_py/code_checker_vulture/runners.py` (model lives there)
- `src/mcp_tools_py/code_checker_tach/runners.py` (model lives there)
- Tests: each package's runner tests (`tests/test_code_checker_mypy/test_runners.py`,
  `tests/test_code_checker_bandit/test_runners.py`,
  `tests/test_code_checker_deptry/test_runners.py`,
  `tests/test_code_checker_vulture/test_runners.py`,
  `tests/test_code_checker_tach/test_runners.py`; for pylint, the file that
  already tests `get_pylint_results` — find it with a search)

## WHAT

Append one field, **last and defaulted**, to each NamedTuple:

```python
timed_out: bool = False
```

Models: `MypyResult`, `PylintResult`, `BanditResult`, `DeptryResult`,
`VultureResult`, `TachResult`.

## HOW

Each runner's existing `if result.timed_out:` return adds `timed_out=True`
(keyword argument; `VultureResult`/`TachResult` are built positionally today —
add the keyword at the end). Nothing else changes.

## ALGORITHM

None — data only.

## DATA

On timeout: same `error` string as today, plus `timed_out=True`.
Every other return: `timed_out=False` (default).

## Tests (write first)

Per runner, mock `execute_command` to return a timed-out `CommandResult`
(follow each test file's existing timeout test, if any) and assert
`result.timed_out is True` and the `error` string is unchanged. One non-timeout
case per runner asserts `timed_out is False` (reuse an existing test by adding
the assertion).
