# Step 2 — Tool-wrapper shim, `GuardedMCP` raises `ToolError`, busy and `sleep` errors

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md` exactly.
> Write the tests first, then the code. One commit for this step.

## Goal

Every registered tool goes through `wrap_tool`. A `ToolFailure` (or any other
exception) reaches the client as `isError: true`; its message is bounded by
`guard_output` first. The busy reply and `sleep`'s range errors become errors.

## WHERE

- New: `src/mcp_tools_py/utils/tool_wrapper.py`,
  `tests/test_is_error/__init__.py`, `tests/test_is_error/_session.py`,
  `tests/test_is_error/test_wrapper_rows.py`
- Modified: `src/mcp_tools_py/utils/mcp_protocols.py`, `src/mcp_tools_py/server.py`,
  `src/mcp_tools_py/utility_tools.py`, `.importlinter`, `.claude/CLAUDE.md`,
  `tests/test_shim_reexports.py`, `tests/test_tool_concurrency.py`,
  `tests/test_output_guard.py`, `tests/test_utility_tools.py`,
  `tests/test_formatter_tools.py`

## WHAT

```python
# utils/tool_wrapper.py
"""Re-export shim over mcp_coder_utils.tool_wrapper."""
from mcp_coder_utils.tool_wrapper import ToolFailure, wrap_tool
__all__ = ["ToolFailure", "wrap_tool"]
```

```python
# utils/mcp_protocols.py
class GuardedMCP:
    def __init__(self, mcp: FastMCPProtocol, *, error_class: Callable[[str], Exception]) -> None: ...
```

```python
# server.py, in ToolServer.__init__ next to the lazy FastMCP import
from mcp.server.fastmcp.exceptions import ToolError
guarded = GuardedMCP(self.mcp, error_class=ToolError)
```

```python
# tests/test_is_error/_session.py
async def call_tool(project_dir: Path, name: str, args: dict[str, Any]) -> tuple[bool, str]:
    """Call `name` on a real ToolServer through an in-memory client session."""
```

## HOW

- `GuardedMCP.tool().decorator`:
  - `guarded`: wrap the call in `try/except ToolFailure as exc:
    raise ToolFailure(guard_output(str(exc))) from exc`.
  - `locked_call`: when the lock wait times out, `raise ToolFailure(message)` instead of
    `return message` (keep the log line).
  - After the docstring line is appended, register
    `wrap_tool(wrapper, error_class=self._error_class, name=name,
    expected=(Exception,), max_error_chars=GUARD_CHARS)`; set `GUARD_ATTR` and
    `LOCK_KEY_ATTR` on the wrapped function (the object passed to `register`).
  - `_lock_doc_line`: "… a call that waits more than 10 s for a running one fails with a
    busy error instead."
- `sleep`: `raise ToolFailure("Error: sleep_seconds must be >= 0.")` / `<= 300.`;
  docstring `Returns:` → "Confirmation string." plus `Raises: ToolFailure: …`.
- `.importlinter` `ignore_imports`: add `mcp_tools_py.utils.tool_wrapper -> mcp_coder_utils`.
- `.claude/CLAUDE.md` shim table: add `Tool failures (ToolFailure, wrap_tool) |
  mcp_tools_py.utils.tool_wrapper`.
- `_session.call_tool`: `create_server(project_dir).mcp` →
  `create_connected_server_and_client_session` → `session.call_tool(name, args)` →
  return `(result.isError, result.content[0].text)` (as in `tests/test_tool_output_schema.py`).

## ALGORITHM

```
guarded(*a, **kw):
    try: result = func(*a, **kw)
    except ToolFailure as exc: raise ToolFailure(guard_output(str(exc))) from exc
    return guard_output(result) if isinstance(result, str) else result
registered = wrap_tool(wrapper, error_class=..., expected=(Exception,), max_error_chars=GUARD_CHARS)
```

## DATA

`ToolFailure(message: str)`; client sees `isError: true` and
`"Error executing tool <name>: <message>"`.

## TESTS (write first)

- `tests/test_shim_reexports.py`: `ToolFailure` and `wrap_tool` are the upstream objects.
- `tests/test_is_error/test_wrapper_rows.py` (client session via `GuardedMCP` on a
  `FastMCP("test")` with `error_class=ToolError`, and via `call_tool` for `sleep`):
  - busy: second call to a locked tool → `isError` true, busy text;
  - `sleep(sleep_seconds=-1)` and `301` → true; `sleep(0)` → false;
  - a tool raising `ToolFailure` with 1 000 lines → true, text keeps the last line and
    contains `GUARD_HINT`;
  - a tool raising `KeyError` → true;
  - a tool returning text → false, text unchanged.
- `tests/test_tool_concurrency.py`: `_server()` passes `error_class=ToolError`; busy
  assertions check `result.isError` and the busy pattern in the text; the lock doc line
  assertion uses the new wording.
- `tests/test_output_guard.py`: construct `GuardedMCP(..., error_class=...)`; registered
  function is the wrapped one (attributes still set).
- `tests/test_utility_tools.py`: range errors → `pytest.raises(ToolFailure)`.
- `tests/test_formatter_tools.py`: the `GuardedMCP(mock_mcp)` construction (line 31)
  passes the now-required `error_class=` keyword (e.g. `ToolError`).
- Slow or integration tests: none.
