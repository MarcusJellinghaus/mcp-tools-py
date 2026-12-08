# Step 1 — Test capture helper (no behaviour change)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`.
> Add `tests/_tool_capture.py` with its test, migrate the listed capture sites
> to it, and convert the 17 `@pytest.mark.asyncio` tests in
> `tests/test_server_params.py` to plain `def`. No production code changes.
> Run pylint, mypy and the **full** pytest suite (including `integration`) —
> all must pass. Format, then commit as one commit.

## Why first

Step 2 turns every tool registered through `GuardedMCP` into a coroutine
function. Tests that capture tools and call them directly would then get
coroutines. This step routes all those captures through one helper that turns
coroutine functions into sync callables and passes sync functions through
unchanged — so it is green on today's code and step 2 needs no test churn.

## WHERE

- New: `tests/_tool_capture.py` (pattern: `tests/_pytest_results.py`)
- New: `tests/test_tool_capture.py`
- Modified (capture sites):
  - `tests/test_tool_availability/_helpers.py` — delete `_capture_tools`
  - `tests/test_tool_availability/test_handler_short_circuit.py` — use `capture_tools(mock_fastmcp.return_value)`
  - `tests/test_server_params.py` — `_get_tool` uses `tools_from_mock`; replace the inline comprehension in `test_run_pylint_check_signature`; 17 `@pytest.mark.asyncio async def` → plain `def`, decorator removed
  - `tests/_coverage_project.py`
  - `tests/test_pytest_tool_workers.py`
  - `tests/test_formatter_tools.py` — `_capture_run_format_code` uses `capture_tools(mock_mcp)`
  - `tests/test_code_checker_pytest/test_config_notes_reply.py`
  - `tests/test_code_checker_pytest/test_output_budget.py`
  - `tests/test_code_checker_pytest/test_report_tail_reply.py`
  - `tests/test_code_checker_pytest/test_integration_test_paths.py` (`integration`)
  - `tests/test_code_checker_pytest/test_integration_marker_hint.py` (`integration`; `test_integration_report_flags.py` imports its `_tool`)
- Do **not** touch bare-mock captures (no `GuardedMCP` involved): `tests/test_checker_tools.py::_capture_tool`, `tests/test_target_directories_call_sites.py::_capture_tools`, `tests/test_utility_tools.py`, `tests/test_registrars.py`, `tests/test_refactoring/test_refactoring_tools.py`.

Find every remaining site with
`search_files(pattern="call_args_list for f in|_capture_tools", glob="tests/**/*.py")`.

## WHAT

```python
# tests/_tool_capture.py
"""Test helpers that turn registered MCP tools into plain sync callables."""

def sync_tool(fn: Callable[..., Any]) -> Callable[..., Any]:
    """Sync callable running coroutine function `fn` with asyncio.run; sync `fn` unchanged."""

def capture_tools(mock_mcp: MagicMock) -> dict[str, Callable[..., Any]]:
    """Make `mock_mcp.tool()` capture each registered tool, wrapped by sync_tool, by name."""

def tools_from_mock(mock_tool: MagicMock) -> dict[str, Callable[..., Any]]:
    """Registered tools by name from a mocked tool decorator's call_args_list, wrapped by sync_tool."""
```

## HOW

- `capture_tools` is for the "decorator fills a dict while the server is built"
  style: `_helpers` callers pass `mock_fastmcp.return_value`,
  `test_formatter_tools` passes its `mock_mcp`.
- `tools_from_mock` is for the "extract after build" style
  (`mock_fastmcp.return_value.tool.return_value = mock_tool`).
- `sync_tool` uses `functools.wraps`, so `__name__`, `__doc__` and
  `inspect.signature` (follows `__wrapped__`) are preserved.
- Tests using `_coverage_project.py` indirectly (`test_pytest_tool_combine.py`,
  `test_pytest_tool_coverage.py`, `test_pytest_tool_reuse.py`,
  `test_subprocess_tracing.py`) stay untouched.
- The converted `test_server_params.py` tests never awaited anything; they must
  be plain `def` because `asyncio.run` raises inside a running loop.

## ALGORITHM

```
sync_tool(fn):
    if not inspect.iscoroutinefunction(fn): return fn
    @functools.wraps(fn)
    def call(*args, **kwargs): return asyncio.run(fn(*args, **kwargs))
    return call
capture_tools(mock_mcp):
    tools = {}
    def capture(fn): tools[fn.__name__] = sync_tool(fn); return fn
    mock_mcp.tool.return_value = capture; return tools
tools_from_mock(mock_tool):
    return {c.args[0].__name__: sync_tool(c.args[0]) for c in mock_tool.call_args_list}
```

## DATA

- `sync_tool` → callable returning the tool's result (`str` or `dict`).
- `capture_tools` / `tools_from_mock` → `dict[str, Callable[..., Any]]` keyed by
  `__name__`. `capture_tools` returns the dict before the server is built; it
  fills during registration.

## Tests first — `tests/test_tool_capture.py`

1. `sync_tool` on an `async def add(a: int, b: int = 1) -> int` (with a
   docstring): calling it returns the sum; `__name__`, `__doc__` and
   `inspect.signature` match the original.
2. `sync_tool` on a sync function returns the same object (`is`).
3. `capture_tools(mock)`: calling `mock.tool()(async_fn)` returns `async_fn`
   unchanged and the dict holds a sync callable under its name.
4. `tools_from_mock(mock_tool)` after `mock_tool(async_fn)`: dict maps name to
   a sync callable returning the result.
