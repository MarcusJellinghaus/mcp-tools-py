# Step 1 — Timeout source: `configured_timeout` + `timeout_text`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`.
> Write the tests first, then the code. Keep `get_check_timeout`'s behaviour
> and `int` return unchanged. One commit.

## WHERE

- `src/mcp_tools_py/utils/project_config.py`
- `src/mcp_tools_py/toolkit_checks.py`
- Tests: `tests/test_project_config.py`, `tests/test_toolkit_check.py`

## WHAT

```python
# project_config.py
def _configured_key(section: dict[str, object], tool: ToolName) -> tuple[str, int] | None:
    """First of `<tool>-timeout`, `check-timeout` present in `section`, validated."""

def configured_timeout(project_dir: str, tool: ToolName) -> str | None:
    """Text of the [tool.mcp-tools-py] key that sets `tool`'s timeout, or None."""

# toolkit_checks.py
def timeout_text(context: ToolContext, tool: ToolName) -> str:
    """`timed out after N s (<source>)` for the limit `context` gives `tool`."""
```

## HOW

- `get_check_timeout` replaces its inline `for key in (...)` loop with
  `_configured_key(section, tool)`; precedence and error messages unchanged.
- `toolkit_checks` imports `configured_timeout`, `DEFAULT_CHECK_TIMEOUT`,
  `DEFAULT_PYTEST_TIMEOUT`, `ToolName` from `project_config`.
- `timeout_text` comment must state the invariant: in the toolkit path
  `context.check_timeout` only ever holds the toolkit's own default, since
  `toolkit._build_context` never sets `--check-timeout`.

## ALGORITHM

```
seconds = context.resolve_timeout(tool)
if context.check_timeout is not None: default = f"{'test' if tool == 'pytest' else 'check'} default {context.check_timeout} s"
elif tool == "pytest":                default = f"pytest default {DEFAULT_PYTEST_TIMEOUT} s"
else:                                 default = f"default {DEFAULT_CHECK_TIMEOUT} s"
setting = configured_timeout(str(context.project_dir), tool)
return f"timed out after {seconds} s ({f'{setting}; {default}' if setting else default})"
```

## DATA

- `configured_timeout` → `"pylint-timeout = 300 in pyproject.toml [tool.mcp-tools-py]"`,
  `"check-timeout = 30 in pyproject.toml [tool.mcp-tools-py]"`, or `None`.
  Invalid values raise `ValueError` exactly as `get_check_timeout` does.
- `timeout_text` → e.g. `"timed out after 300 s (pylint-timeout = 300 in pyproject.toml [tool.mcp-tools-py]; check default 600 s)"`.

## Tests (write first)

`tests/test_project_config.py`:
- no pyproject / no section → `None`
- `pylint-timeout = 300` → pylint text; mypy → `None`
- both `pylint-timeout` and `check-timeout` → the tool key wins
- only `check-timeout = 30` → check-timeout text for any tool
- invalid value → `ValueError` naming the key

`tests/test_toolkit_check.py` (new class `TestTimeoutText`, build a
`ToolContext` over `tmp_path`, use `dataclasses.replace` for `check_timeout`):
- mypy, `check_timeout=600`, no pyproject → `"timed out after 600 s (check default 600 s)"`
- ruff, no `check_timeout` → `"timed out after 120 s (default 120 s)"`
- pytest, no `check_timeout` → `"timed out after 300 s (pytest default 300 s)"`
- pytest, `check_timeout=1800` → `"... (test default 1800 s)"`
- pylint, `check_timeout=600`, `pylint-timeout = 300` → target text above
