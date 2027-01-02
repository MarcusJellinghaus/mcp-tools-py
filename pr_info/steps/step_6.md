# Step 6: digest lines for one module

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_6.md`, then implement
> step 6 only. This is a refactoring: the digest must stay identical. Run the
> integration tests once at the end of this step.

## WHERE

`src/mcp_tools_py/code_checker_pytest/coverage.py`

## WHAT

```python
def _module_lines(path: str, missing: int, entry: dict[str, Any]) -> tuple[list[str], bool]:
    """Returns (lines, functions_missing)."""
```

## ALGORITHM

```
lines = [header with missing count and percent]
if "functions" not in entry: add file-level ranges; return lines, True
add the top functions, widest-name aligned, and the "more functions" line
return lines, False
```

## HOW

`format_coverage_digest` loops over `gaps[:max_modules]`, extends `lines`, and
remembers if any module reported missing `functions`. That adds the one common
"Per-function detail needs coverage >= 7.6.0" line, as today.

## DATA

Lines of one module and the missing-`functions` flag.

## TESTS

No new test: `tests/test_code_checker_pytest/test_coverage.py`,
`test_coverage_zero_list.py` and `test_coverage_package_table.py` cover the
digest. If the file-level fallback line is not asserted there, add that test
before moving the code.

Integration: the whole `integration` marker group (required once by the issue).
