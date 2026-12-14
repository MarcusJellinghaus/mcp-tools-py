# Step 1 — Skip `[Info:` lines when finding the lint-imports state header

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`.
> Follow TDD: add the parametrized test first and watch the info + BROKEN, info + ERROR and
> both path cases fail. Then change `_run_lint_imports` so they pass. Keep the change
> minimal and don't touch the existing lint-imports tests. Run the project's required checks
> and commit the test and the fix together in one commit.

## Precondition

`_run_lint_imports` in `src/mcp_tools_py/toolkit_checks.py` must still derive `header` with
`next((line for line in report.splitlines() if line.strip()), "")`. If the header is derived
some other way (for example because #330 landed first and restructured it), write one line to
`pr_info/.blocked.txt` and stop.

## WHERE

- Test: `tests/test_toolkit_check.py`. The module-level constant goes next to `_RUFF_FINDING` /
  `_BANDIT_FINDING`, and the new test method goes in `class TestRunCheckFull` after
  `test_lint_imports_config_error_is_error`.
- Code: `src/mcp_tools_py/toolkit_checks.py`, function
  `_run_lint_imports(context: ToolContext, depth: str) -> ActionResult`.

## WHAT

### Test (write first)

Module constant. It copies the real text of `_cwd_info_line` in
`src/mcp_tools_py/code_checker_lint_imports/runners.py`, with the directory left as the only
variable part:

```python
_CWD_INFO = (
    "[Info: not added to PYTHONPATH, already lint-imports' working "
    "directory: {} — the package is importable from there without it]"
)
```

Test method:

```python
@pytest.mark.parametrize(
    ("report", "expected_status"),
    [
        (_CWD_INFO.format("/work/repo") + "\n=== BROKEN: 1 of 2 contracts failed ===\n"
         "Contracts: 1 kept, 1 broken\nBroken contracts:\n  - Layered Architecture\n",
         "findings"),
        (_CWD_INFO.format("/work/repo")
         + "\n=== ERROR: lint-imports output could not be parsed ===\n", "error"),
        (_CWD_INFO.format("/work/repo") + "\n=== PASSED ===\nContracts: 2 kept, 0 broken\n",
         "ok"),
        (_CWD_INFO.format("/work/BROKEN_repo")
         + "\n=== PASSED ===\nContracts: 2 kept, 0 broken\n", "ok"),
        (_CWD_INFO.format("/work/ERROR_repo")
         + "\n=== PASSED ===\nContracts: 2 kept, 0 broken\n", "ok"),
    ],
    ids=["info-broken", "info-error", "info-passed", "broken-in-path", "error-in-path"],
)
def test_lint_imports_state_header_follows_info_lines(
    self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    report: str, expected_status: str,
) -> None:
```

The body copies the setup of the existing lint-imports tests:
`_write_check_project(tmp_path, _CLEAN_SRC)`, `_patch_full_depth_clean(monkeypatch)`, then
monkeypatch `mcp_tools_py.toolkit_checks.run_lint_imports_check_impl` to
`lambda *args, **kwargs: report`. Run
`PythonToolkit().run(ActionRequest(action="check", depth="full", project_dir=tmp_path, params={}))`
and assert `result.status == expected_status`.

Before the fix, four cases fail: `info-broken` and `info-error` come back `ok`,
`broken-in-path` comes back `findings`, and `error-in-path` comes back `error`. `info-passed`
passes either way.

### Implementation

In `_run_lint_imports`, add the prefix condition to the existing generator:

```python
header = next(
    (
        line
        for line in report.splitlines()
        if line.strip() and not line.startswith("[Info:")
    ),
    "",
)
```

Leave everything else in the function unchanged, including the docstring and the three
branches.

## HOW

- No new imports, decorators or helpers.
- The runner writes info lines unindented at the start of the report, so `startswith` needs no
  `lstrip`.

## ALGORITHM

```
for line in report.splitlines():
    skip blank lines
    skip lines starting with "[Info:"
    header = first remaining line (or "" if none)
"ERROR" in header -> error; "BROKEN" in header -> findings; else -> ok
```

## DATA

- `header: str`: the `=== PASSED|BROKEN…|ERROR… ===` line, or `""`.
- The `ActionResult` shapes are unchanged:
  - ERROR → `ActionResult(status="error", summary=report)`
  - BROKEN → `ActionResult(status="findings", summary="lint-imports found contract violations.", findings=[Finding(key=f"lint-imports|{depth}", message=report)], fix_text=report)`
  - otherwise → `ActionResult(status="ok", summary="lint-imports found no issues.")`

## Commit

`fix(toolkit): skip [Info:] lines when reading the lint-imports state header`
