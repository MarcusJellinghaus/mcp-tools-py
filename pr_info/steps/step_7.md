# Step 7 — Marker reads (`_registered_markers`, `collect_marks`)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_7.md`.
> Write the tests first, then the code. Steps 1–6 are done. The `verify`
> "marker groups" warning must keep today's message text. One commit.

## WHERE

- `src/mcp_tools_py/toolkit.py` — `_registered_markers`, `_marker_group_items`, `_run_test`
- `src/mcp_tools_py/toolkit_pytest.py` — `collect_marks`
- Tests: `tests/test_toolkit_markers.py`, `tests/test_toolkit_verify.py`,
  `tests/test_toolkit_unattended.py` (patches of `_registered_markers` that return a `str`)

## WHAT

```python
def _registered_markers(context: ToolContext) -> list[str] | ActionResult: ...

def _marker_read_error(summary: str, message: str) -> ActionResult:
    """status="error", summary=summary, raw=message (today's text, kept for verify)."""
```

## HOW

- `_registered_markers`, per failure (`message` = today's text, unchanged):
  - timeout → `_marker_read_error(f"pytest (marker read) {timeout_text(context, 'pytest')}", message)`
  - execution error / exit 0 with no marker lines → `_marker_read_error(_named("pytest", message), message)`
  - non-zero exit → `_marker_read_error(_named("pytest", f"{_MARKER_READ_FAILED}: exit code {rc}" + (f" - {last}" if last else "")), message)` with `last = _last_line(output)` (import `_last_line` from `toolkit_pytest`).
- `_run_test` (quick and unattended): `if isinstance(names, ActionResult): return names`.
- `_marker_group_items`: `VerifyItem(name="marker groups", status="warning", message=names.raw)`.
- `collect_marks` timeout: `f"{_MARKS_FAILED}: {timeout_text(context, 'pytest')}"`.
- Update the `_registered_markers` docstring.

## ALGORITHM

```
if result.timed_out: return _marker_read_error(f"pytest (marker read) {timeout_text(context, 'pytest')}", timeout_message)
if result.execution_error: return _marker_read_error(_named("pytest", msg), msg)
if result.return_code != 0: return _marker_read_error(_named("pytest", f"{_MARKER_READ_FAILED}: exit code {rc}{tail}"), msg)
names = parse(...); return names or _marker_read_error(_named("pytest", msg), msg)
```

## DATA

- quick marker-read timeout → summary `"pytest (marker read) timed out after 300 s (pytest default 300 s)"`, raw `"Could not read the project's pytest markers: timed out after 300 seconds."`
- unattended marker-read timeout → `"… 1800 s (test default 1800 s)"`
- `collect_marks` timeout → `"could not collect the tests' markers: timed out after 300 s (pytest default 300 s)"`

## Tests (write first)

- **Done when:** `tests/test_toolkit_markers.py::test_timeout_is_error` asserts
  the exact quick summary above and no `\n`; add an unattended variant.
- non-zero exit with a 3-line stderr → summary
  `"pytest: Could not read the project's pytest markers: exit code 4 - <last line>"`,
  raw is today's multi-line message.
- `collect_marks` timeout test (`test_timeout_is_message`) asserts the source text.
- `tests/test_toolkit_verify.py`: the "marker groups" item message equals
  today's message on a failed read.
- `tests/test_toolkit_unattended.py`: patches returning a marker-read `str`
  now return `ActionResult(status="error", summary=…, raw=…)`; update the
  exact marker-read summary assertion.
