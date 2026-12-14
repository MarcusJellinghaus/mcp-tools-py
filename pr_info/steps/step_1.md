# Step 1 — Timeout source: `configured_timeout`, `ToolContext.toolkit_default_timeout`, `timeout_text`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`.
> Write the tests first, then the code. Keep `get_check_timeout`'s behaviour
> and `int` return unchanged. One commit.

## WHERE

- `src/mcp_tools_py/utils/project_config.py`
- `src/mcp_tools_py/utils/tool_context.py`
- `src/mcp_tools_py/toolkit_checks.py` (`timeout_text`, `_run_check`)
- `src/mcp_tools_py/toolkit.py` (`_run_test`)
- Tests: `tests/test_project_config.py`, `tests/test_tool_context.py`,
  `tests/test_toolkit_check.py`

## WHAT

```python
# project_config.py
def _configured_key(section: dict[str, object], tool: ToolName) -> tuple[str, int] | None:
    """First of `<tool>-timeout`, `check-timeout` present in `section`, validated."""

def configured_timeout(project_dir: str, tool: ToolName) -> str | None:
    """Text of the [tool.mcp-tools-py] key that sets `tool`'s timeout, or None."""

# tool_context.py — new last field (after tool_environment), defaulted
toolkit_default_timeout: int | None = None

# toolkit_checks.py
def timeout_text(context: ToolContext, tool: ToolName) -> str:
    """`timed out after N s (<source>)` for the limit `context` gives `tool`."""
```

## HOW

- `get_check_timeout` replaces its inline `for key in (...)` loop with
  `_configured_key(section, tool)`; precedence and error messages unchanged.
- `ToolContext.toolkit_default_timeout`: the default a toolkit action uses
  in place of the built-in default (issue decisions 4 and 13). Document it
  in the class docstring. `resolve_timeout` passes
  `self.check_timeout if self.check_timeout is not None else self.toolkit_default_timeout`
  as `get_check_timeout`'s `cli_timeout` argument, so precedence is
  explicit → `<tool>-timeout` → `check-timeout` → `--check-timeout` →
  toolkit default → built-in default. `get_check_timeout`'s signature is
  unchanged.
- `_run_check`: `long_context = replace(context, toolkit_default_timeout=_LONG_CHECK_TIMEOUT)`
  (was `check_timeout=`).
- `_run_test`: `context = replace(context, toolkit_default_timeout=_LONG_TEST_TIMEOUT)`
  for every depth but `quick` (was `check_timeout=`).
- `toolkit_checks` imports `configured_timeout`, `DEFAULT_CHECK_TIMEOUT`,
  `DEFAULT_PYTEST_TIMEOUT`, `ToolName` from `project_config`.
- `timeout_text` reads the default label from `toolkit_default_timeout`,
  never from `check_timeout`.

## ALGORITHM

```
seconds = context.resolve_timeout(tool)
kind = "test" if tool == "pytest" else "check"
if context.check_timeout is not None:           default = f"--check-timeout {context.check_timeout} s"
elif context.toolkit_default_timeout is not None: default = f"{kind} default {context.toolkit_default_timeout} s"
elif tool == "pytest":                           default = f"pytest default {DEFAULT_PYTEST_TIMEOUT} s"
else:                                            default = f"default {DEFAULT_CHECK_TIMEOUT} s"
setting = configured_timeout(str(context.project_dir), tool)
return f"timed out after {seconds} s ({f'{setting}; {default}' if setting else default})"
```

(`--check-timeout` never occurs in the toolkit path — `_build_context` leaves
it `None` — but the branch keeps the label correct if it ever is set.)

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

`tests/test_tool_context.py`:
- `toolkit_default_timeout=600`, no pyproject → `resolve_timeout("mypy") == 600`
- `toolkit_default_timeout=600`, `check_timeout=50` → `50` (`--check-timeout` wins)
- `toolkit_default_timeout=600`, `mypy-timeout = 30` in pyproject → `30`
- existing `int`-return tests stay green unchanged

`tests/test_toolkit_check.py` (new class `TestTimeoutText`, build a
`ToolContext` over `tmp_path`, use `dataclasses.replace` for
`toolkit_default_timeout`):
- mypy, `toolkit_default_timeout=600`, no pyproject → `"timed out after 600 s (check default 600 s)"`
- ruff, no default set → `"timed out after 120 s (default 120 s)"`
- pytest, no default set → `"timed out after 300 s (pytest default 300 s)"`
- pytest, `toolkit_default_timeout=1800` → `"... (test default 1800 s)"`
- pylint, `toolkit_default_timeout=600`, `pylint-timeout = 300` → target text above

Existing tests that pin the 600 s / 1800 s timeouts passed to the runners
(e.g. `timeout_seconds == 1800` in `tests/test_toolkit_unattended.py`,
`test_project_check_timeout_wins`, `test_check_timeout_setting_wins`) must
stay green unchanged.
