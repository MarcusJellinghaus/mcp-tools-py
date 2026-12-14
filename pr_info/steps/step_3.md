# Step 3 — lint-imports structured report

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md`.
> Write the tests first, then the code. `run_lint_imports_check_impl` must
> return exactly what it returns today. One commit.

## WHERE

- `src/mcp_tools_py/code_checker_lint_imports/runners.py`
- Tests: `tests/test_code_checker_lint_imports/test_runners.py`

## WHAT

```python
class LintImportsReport(NamedTuple):
    """The report text of one lint-imports run, and whether it timed out."""
    text: str
    timed_out: bool = False

def lint_imports_report(
    lint_imports_binary: str,
    project_dir: str,
    extra_args: list[str] | None = None,
    timeout_seconds: int = DEFAULT_CHECK_TIMEOUT,
    *,
    python_executable: str,
) -> LintImportsReport: ...

@log_function_call
def run_lint_imports_check_impl(...same signature...) -> str:
    return lint_imports_report(...).text
```

## HOW

Move the current body of `run_lint_imports_check_impl` into
`lint_imports_report`; every `return <str>` becomes
`return LintImportsReport(<str>)`, the timeout return becomes
`LintImportsReport(<same str>, timed_out=True)`. The public function keeps its
decorator, signature and docstring and delegates.

If `_run_lint_imports` or this runner has already been changed by #331 (PR
#332) when you start, keep #331's changes and apply this split on top of them.

## ALGORITHM

```
report = lint_imports_report(binary, project_dir, extra_args, timeout_seconds, python_executable=...)
return report.text
```

## DATA

`LintImportsReport(text="=== ERROR: lint-imports timed out after 5 seconds ===", timed_out=True)`
on a timeout; `timed_out=False` otherwise.

## Tests (write first)

- timed-out `execute_command` → `lint_imports_report(...).timed_out is True`
  and `.text` equals the existing timeout string
- a PASSED run → `timed_out is False`
- existing `run_lint_imports_check_impl` tests stay green unchanged
