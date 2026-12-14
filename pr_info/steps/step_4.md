# Step 4 — `check@*` error summaries

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md`.
> Write the tests first, then the code. Steps 1–3 are done: `timeout_text`,
> the `timed_out` flags and `lint_imports_report` exist. One commit.

## WHERE

- `src/mcp_tools_py/toolkit_checks.py`
- `src/mcp_tools_py/utils/project_config.py` (`hint` flag)
- Tests: `tests/test_toolkit_check.py`, `tests/test_toolkit_check_mypy.py`,
  `tests/test_toolkit_check_tach.py`, `tests/test_toolkit_check_vulture.py`,
  `tests/test_project_config.py` (or the file that tests
  `resolve_source_directories`)

## WHAT

```python
# toolkit_checks.py
def _named(label: str, text: str) -> str:
    """`text` on one line, led by `label: ` unless it already starts with `label` (case-insensitive)."""

def _timed_out(context: ToolContext, tool: ToolName, details: str | None) -> ActionResult:
    """status="error", summary=f"{tool} {timeout_text(context, tool)}", raw=details or ""."""

def _name_error(tool: str, result: ActionResult) -> ActionResult:
    """An error result with a one-line, tool-named summary; other statuses unchanged."""

# project_config.py — keyword-only flag, default keeps today's text
def _resolve_source_dirs(project_dir, explicit, label, arg_name, *, hint: bool = True) -> list[str] | str
def resolve_source_directories(project_dir, target_directories, *, hint: bool = True) -> list[str] | str
def resolve_coverage_source(project_dir, coverage_source, *, hint: bool = True) -> list[str] | str
```

## HOW

- `_run_check`: `results = [_name_error(tool, runner(...)) for tool in tools]`.
- Timeout branch, first after the run, in each runner function:
  - `_run_mypy`: `if result.timed_out: return _timed_out(long ctx, "mypy", result.error)` (the cache/command/cwd/interpreter lines go to `raw`). Remove the `MYPY_EXIT_PREFIX` special case (and its import if unused) — `_name_error` collapses every error.
  - `_run_pylint`, `_run_bandit`, `_run_deptry`: `if result.timed_out: return _timed_out(context, tool, result.error)`.
  - `_run_vulture`, `_run_tach`: same, before the existing `result.error is not None` branch.
  - `_run_ruff`: replace the existing `result.timed_out` branch with `return _timed_out(context, "ruff", None)`.
  - `_run_lint_imports`: call `lint_imports_report(...)`; on `.timed_out` return `_timed_out(...)`. On an ERROR report: `summary` = the report's state line (the first line starting with `===`, stripped of `=` and spaces, e.g. `ERROR: could not locate pkg: …`), `raw` = full report. Do not use the first line: `[Info: …]` lines may precede the state line (#331).
- `_run_deptry`: `resolve_source_directories(project_dir, None, hint=False)`.
- `_resolve_source_dirs`: when `hint` is False, omit the trailing `Pass {arg_name} explicitly.` sentence.
- Runner strings and MCP tools are not touched.

## ALGORITHM

```
# _name_error
if result.status != "error": return result
text = result.summary.strip()
raw = result.raw or (text if "\n" in text else "")
return replace(result, summary=_named(tool, text), raw=raw)
# _named
line = " ".join(text.split()); return line if line.lower().startswith(label.lower()) else f"{label}: {line}"
```

## DATA

- `mypy` timeout → summary `"mypy timed out after 600 s (check default 600 s)"`, raw = runner's multi-line error.
- `pylint` error `"No valid target directories found. Checked: []"` → `"pylint: No valid target directories found. Checked: []"`.
- `unavailable_message` / `"tach check timed out…"` / `"vulture failed to run…"` already start with the tool → unchanged.
- `_merge` still joins parts with `"; "`.

## Tests (write first)

- **Target (Done when):** `tests/test_toolkit_check.py` — tmp `pyproject.toml`
  with `[tool.mcp-tools-py]\npylint-timeout = 300\n` and a `src` dir; mypy
  mocked clean, `get_pylint_results` mocked to
  `PylintResult(1, [], error="timed out after 300 seconds", timed_out=True)`;
  `check@standard` summary ==
  `"mypy found no issues.; pylint timed out after 300 s (pylint-timeout = 300 in pyproject.toml [tool.mcp-tools-py]; check default 600 s)"`
  and `"\n" not in summary`.
- `tests/test_toolkit_check_mypy.py`: replace `test_timeout_keeps_newlines_and_advice`
  with a test using `MypyResult(1, [], error="timed out after 600 seconds\nCache: …\nRetry with a larger timeout_seconds (this run used 600).", timed_out=True)`:
  summary == `"mypy timed out after 600 s (check default 600 s)"`, no `"Retry"`
  in summary, raw == the error. Existing `new-failure` case stays green.
- tach/vulture timeout tests: build results with `timed_out=True`; assert
  summary == `"tach timed out after 120 s (default 120 s)"` /
  `"vulture timed out after 120 s (default 120 s)"`.
- One-line naming: pylint error `"line one\nline two"` → summary
  `"pylint: line one line two"`, raw `"line one\nline two"`.
- deptry with no source dirs outside tests → summary starts with
  `"deptry: Error resolving source directories"` and has no `"Pass target_directories"`.
- lint-imports ERROR report that starts with
  `=== ERROR: lint-imports output could not be parsed ===` (no `[Info: …]`
  line before it — state-header detection with info lines is #331's scope)
  followed by body lines → summary
  `"lint-imports: ERROR: lint-imports output could not be parsed"`, raw = the
  full report.
- `resolve_source_directories(..., hint=False)` omits the hint; default keeps it.
