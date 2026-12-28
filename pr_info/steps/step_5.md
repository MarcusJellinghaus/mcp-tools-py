# Step 5 — lint-imports and tach tools

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md` exactly.
> Do the precondition probes first, then write the tests, then the code. One commit for
> this step.

## Goal

`run_lint_imports_check` and `run_tach_check` raise `ToolFailure` when the tool could
not run. Broken contracts, tach diagnostics, a syntax error in the checked code
(lint-imports) and an unparsable file (tach) stay normal replies. A missing tach config
is an error in the MCP tool but stays a finding in the toolkit (intended).

## Preconditions (probe first, in `.scratch/test_probe_360_lint_tach.py`, then delete it)

1. lint-imports on a `tmp_path` project whose root package has a module with a syntax
   error prints a line containing `Syntax error in`. If not, write one line to
   `pr_info/.blocked.txt` and stop.
2. `tach check --output json` on a `tmp_path` project with a valid `tach.toml` and a
   module with a syntax error: record whether the output parses as tach JSON
   (`parse_tach_json`) or ends up in `TachResult.raw`, and with which exit code. If it
   ends up in `raw` and no stable substring tells it from a missing/invalid config
   error, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- Modified: `src/mcp_tools_py/code_checker_lint_imports/runners.py`
  (`LintImportsReport`, `lint_imports_report`, `run_lint_imports_check_impl`),
  `src/mcp_tools_py/checker_tools/lint_imports_tool.py`,
  `src/mcp_tools_py/checker_tools/tach_tool.py`
- New: `tests/test_is_error/test_lint_tach_rows.py`

## WHAT

```python
class LintImportsReport(NamedTuple):
    text: str
    timed_out: bool = False
    output: str = ""
    failed: bool = False   # new: lint-imports could not run or its output is unreadable

_SYNTAX_ERROR = "Syntax error in"
```

`run_lint_imports_check_impl(...) -> str`: tool-only; raises `ToolFailure(report.text)`
when `report.failed`.

## HOW

- `lint_imports_report` sets `failed=True` on: locate failure, timeout, execution
  error, and `state == "ERROR"` when `_SYNTAX_ERROR not in combined`. The report text
  is unchanged. The toolkit (`toolkit_checks.py`) ignores the new field.
- `lint_imports_tool.py`: availability → `raise ToolFailure(...)`; broad except gets
  `except ToolFailure: raise` first and raises `ToolFailure(error_msg) from e`.
- `tach_tool.py`: availability → raise. After `run_tach`:
  `if result.error is not None: raise ToolFailure(result.error)`;
  `output = format_tach_report(result, max_issues=max_issues)`;
  `if result.raw is not None and result.return_code != 0 and not <parse-error signal from probe 2>: raise ToolFailure(output)`.
  (If probe 2 showed parse errors arrive as JSON diagnostics, the signal is not needed.)
  Also `if result.return_code != 0 and result.raw is None and not result.diagnostics:
  raise ToolFailure(output)` — the "tach check failed (exit code N, no output)" case
  (crash).
  Broad except as above.
- `run_tach_check`, `format_tach_report` and `TachResult` are not changed.
- Docstrings: `Returns:` describe the report only; add `Raises: ToolFailure`.

## ALGORITHM

```
lint_imports_report(...):
    ... existing early returns now pass failed=True ...
    state = _classify_state(rc, summary)
    failed = state == "ERROR" and _SYNTAX_ERROR not in combined
    return LintImportsReport(_format_report(...), output=combined, failed=failed)
```

## DATA

`LintImportsReport.failed: bool = False`.

## TESTS (write first)

- `tests/test_is_error/test_lint_tach_rows.py` (real tools on `tmp_path` projects):
  - lint-imports: kept contracts → false; a broken contract → false; a syntax error in
    the checked package → false; `extra_args=["--no-such-option"]` → true; no config → true;
    runner patched to time out → true;
  - tach: clean project → false; a boundary violation → false; an unparsable module →
    false; no `tach.toml` → true; runner patched to time out → true; runner patched
    to return `TachResult(None, 1, [], None)` (non-zero exit, no output) → true, text
    "tach check failed (exit code 1, no output)."
- `tests/test_code_checker_lint_imports/`: `lint_imports_report` sets `failed` for
  each case above; `run_lint_imports_check_impl` raises `ToolFailure` when failed.
- `tests/test_code_checker_tach/`: adjust tool tests that asserted returned error texts.
- `tests/test_tool_availability/test_handler_short_circuit.py`: the lint-imports
  "unavailable" text assertion and the `run_tach_check` call → expect
  `pytest.raises(ToolError)` with the same text instead of a returned text where the
  tool now raises (these tests build a real `ToolServer`, so `GuardedMCP`/`wrap_tool`
  turns the failure into `ToolError`).
- `tests/test_checker_tools.py` (lint-imports and tach tool tests): returned error
  texts → `pytest.raises(ToolFailure)` with the same text.
- `tests/test_toolkit_check_tach.py` and the lint-imports toolkit tests pass unchanged.
- Slow or integration tests: none.
