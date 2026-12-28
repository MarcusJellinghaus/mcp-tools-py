# Step 7 — `run_format_code`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_7.md` exactly.
> Write the tests first, then the code. One commit for this step.

## Goal

`run_format_code` raises `ToolFailure` when a step could not run or a step was skipped;
the message keeps the full report and says which steps completed. "Would reformat",
files changed, and a formatter that only skipped unparsable files stay normal replies.

## WHERE

- Modified: `src/mcp_tools_py/formatter/models.py`, `black_runner.py`,
  `isort_runner.py`, `ruff_runner.py`, `formatter_tools.py`
- New: `tests/test_is_error/test_formatter_rows.py`

## WHAT

```python
@dataclasses.dataclass
class FormatterResult:
    output: str
    success: bool
    files_changed: list[str]
    unparsable_files: list[str] = dataclasses.field(default_factory=list)
    failure: str | None = None   # new: why the step could not run; None when it ran
```

## HOW

- Set `failure` (a short reason, e.g. `"timed out after N seconds"`) wherever a runner
  returns early today: binary not available, timeout, execution error, and
  `_run_failure` in `ruff_runner.py`. Also:
  - `run_ruff_format`: `failure` when `result.return_code == 2` and no
    `Failed to parse` line was found, and on the check-mode JSON parse error;
  - `run_ruff_imports`: `failure` on `return_code == 2` (pre-check and fix run) and on
    the JSON parse error;
  - `run_black`: `failure` when `return_code` is not 0 or 1, except exit 123 where every
    `error:` line is `error: cannot format <path>: Cannot parse…` (a skipped unparsable
    file). `unparsable_files` stays unfilled for black (toolkit status unchanged);
  - `run_isort`: only the early returns (a missing path is refused before isort runs).
- `success`, `unparsable_files` and the runner's stop rule (`runner.py`) are unchanged,
  so the toolkit status does not change.
- `formatter_tools.py`:
  - `resolve_steps`/`validate_steps` `ValueError`, unavailable tool, resolve error
    string, and the `ValueError` around `_run_format_code` → `raise ToolFailure(...)`
    with the current texts.
  - Order: steps → availability → `check_named_paths(project_dir, target_directories,
    "target_directories")` → `resolve_target_directories`.
  - After `_format_results`: if any step has `failure` or a step is missing from
    `results`, build the progress line inline (see ALGORITHM; no new helper) and
    raise `ToolFailure(f"{output}\n\n{line}")`.
- Docstring: `Returns:` report; `Raises: ToolFailure` (step could not run or was skipped).

## ALGORITHM

```
failed  = [s for s in steps if s in results and results[s].failure]
skipped = [s for s in steps if s not in results]
if failed or skipped:
    done = [s for s in steps if s in results and not results[s].failure]
    line = f"Completed steps: {', '.join(done) or '(none)'}. Failed: {', '.join(failed) or '(none)'}. Not run: {', '.join(skipped) or '(none)'}."
    raise ToolFailure(f"{output}\n\n{line}")
```

## DATA

`FormatterResult.failure: str | None = None`.

## TESTS (write first)

- Runner tests (`tests/test_black_runner.py`, `tests/test_isort_runner.py`,
  `tests/test_ruff_format_runner.py`, `tests/test_ruff_imports_runner.py`):
  `failure` set for unavailable, timeout, execution error, ruff exit 2 without a parse
  line, black exit 123 with a non-parse error; `failure is None` for would-reformat,
  black exit 123 with only "Cannot parse" errors, ruff format with an unparsable file.
- `tests/test_is_error/test_formatter_rows.py` (real formatters on `tmp_path` projects):
  formatted project → false; `check_only=True` with an unformatted file → false;
  ruff format with one unparsable file beside good files → false;
  `steps=[]` and `steps=["nope"]` → true; `target_directories=["missing"]` → true;
  runner patched so `black` fails in write mode with steps `["black", "isort"]` → true,
  text contains "Not run: isort".
- `tests/test_formatter_tools.py`, `tests/test_checker_tools_formatting.py`,
  `tests/test_formatter_integration.py`: error-text asserts →
  `pytest.raises(ToolFailure)` / `ToolError`; fixtures create the folders they name.
- `tests/test_formatter_runner.py`, `tests/test_toolkit_format.py` pass unchanged.
- Slow or integration tests: none.
