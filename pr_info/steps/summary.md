# Summary — Sync tools no longer block the event loop (#317)

## Problem

All 19 tools are plain `def`. FastMCP 1.x calls sync tools directly on the event
loop (`call_fn_with_arg_validation`: `return fn(**arguments)`), so one long call
(e.g. a 10-minute `run_pytest_check`) queues every other request, including a 1 s
`run_ruff_check`.

## Architectural / design changes

All production logic changes in one place: `GuardedMCP.tool()` in
`src/mcp_tools_py/utils/mcp_protocols.py`, the single registration point for
every tool. Registrars and the `tool()` call sites are untouched.

### 1. Offload

`GuardedMCP.tool()` registers an `async def` wrapper (`functools.wraps(func)`,
so FastMCP still builds the parameter schema from the wrapped function). FastMCP
sees a coroutine function and awaits it; the wrapper runs the existing sync
guarded function via `asyncio.to_thread` (stdlib, default asyncio executor —
not anyio's limiter, which stdio reading uses).

Call composition:

```
async wrapper
  └─ asyncio.to_thread(locked_call)            # event loop stays free
       └─ [worker thread]
            lock.acquire(timeout=LOCK_WAIT_SECONDS) ── timeout → busy reply
            cancelled? → release, skip tool
            holder = (tool name, monotonic start)
            guarded(...)  = guard_output(log_function_call(tool)(...))
            finally: clear holder, release lock
```

Unlocked tools skip the lock path: `await asyncio.to_thread(guarded, ...)`.

### 2. Per-key locks (in-memory, per `GuardedMCP` instance)

- Central map `TOOL_LOCK_KEYS: dict[str, str | None]` in `mcp_protocols.py`;
  a tool not in the map uses its own name as key; `None` = unlocked.
  - `project-writes`: `run_format_code`, `run_ruff_fix`, `move_symbol`,
    `move_module`, `rename_symbol`
  - `jedi`: `list_symbols`, `find_references`
  - unlocked: `get_library_source`, `search_library_files`, `sleep`
  - 16 tools locked, 3 unlocked.
- Same key serialises; different keys run in parallel.
- Registry on the instance: `self._locks: dict[str, threading.Lock]` (filled at
  decoration time) and `self._holders: dict[str, tuple[str, float]]` (tool name +
  monotonic start, written after acquire, popped before release; a waiter reads
  it once with `.get(key)`).
- `threading.Lock` acquired **inside** the worker thread, so a cancelled call
  whose thread keeps running still holds its lock until the work really ends.
- `LOCK_WAIT_SECONDS: float = 10.0` (module level, read at call time).
- Wrapper attributes: `GUARD_ATTR` (existing) and new `LOCK_KEY_ATTR` (the key
  or `None`), both on the async wrapper.

### 3. Busy reply

After `LOCK_WAIT_SECONDS` without the lock, the call returns plain text (logged),
built by the pure function `_busy_message(tool: str | None, elapsed: float)`:

- `run_pytest_check is already running in this server (started 3 min ago); retry when it finishes.`
- elapsed floored: `started 42 s ago` below 60 s, `started 3 min ago` from 60 s.
- empty holder snapshot (holder just released) → generic line without a tool name:
  `A call sharing this tool's lock is already running in this server; retry when it finishes.`

### 4. Cancellation

The wrapper creates a `threading.Event` per call; on `asyncio.CancelledError` it
sets it, logs `<tool> cancelled` (debug) and re-raises. The thread logs
`waiting for lock <key>` (debug) before acquiring and, after acquiring, skips the
tool if the event is set (logs `<tool> skipped: cancelled while waiting for lock <key>`).

### 5. Generated docstring line

For every locked tool, `GuardedMCP` appends one paragraph to the wrapper's
`__doc__` (FastMCP uses the raw `__doc__` as description), with the docstring's
own indentation:

`Calls of <members> run one at a time in this server; a call that waits more than 10 s for a running one returns a busy message instead.`

`<members>` = tools sharing the key (just the tool itself for an own-name key).
Unlocked tools get no line.

### 6. Docs

Rope docstrings corrected (the subprocess exists because a subprocess can be
killed on timeout and rope's state stays out of the server process — not to keep
the event loop free); architecture, upgrade notes and manual test plan updated.

### Tests

- New `tests/_tool_capture.py`: tests capturing tools through `GuardedMCP` get
  sync callables (`asyncio.run`), preserving `__name__`, `__doc__`, signature.
- New `tests/test_tool_concurrency.py`: in-memory client session
  (`create_connected_server_and_client_session`) with fake tools registered
  through `GuardedMCP`; `threading.Event` / `Barrier` with bounded waits, all
  events set in `finally`.

## Files

### Created

| File | Step |
|---|---|
| `tests/_tool_capture.py` | 1 |
| `tests/test_tool_capture.py` | 1 |
| `tests/test_tool_concurrency.py` | 2 |

### Modified

| File | Step |
|---|---|
| `tests/test_tool_availability/_helpers.py` (drop `_capture_tools`) | 1 |
| `tests/test_tool_availability/test_handler_short_circuit.py` | 1 |
| `tests/test_server_params.py` (helper; 17 async tests → plain `def`) | 1 |
| `tests/_coverage_project.py` | 1 |
| `tests/test_pytest_tool_workers.py` | 1 |
| `tests/test_formatter_tools.py` | 1 |
| `tests/test_code_checker_pytest/test_config_notes_reply.py` | 1 |
| `tests/test_code_checker_pytest/test_output_budget.py` | 1 |
| `tests/test_code_checker_pytest/test_report_tail_reply.py` | 1 |
| `tests/test_code_checker_pytest/test_integration_test_paths.py` | 1 |
| `tests/test_code_checker_pytest/test_integration_marker_hint.py` | 1 |
| `src/mcp_tools_py/utils/mcp_protocols.py` | 2, 3 |
| `tests/test_output_guard.py` | 2, 3 |
| `src/mcp_tools_py/refactoring/rope_tools.py` (docstring) | 4 |
| `src/mcp_tools_py/refactoring/__init__.py` (docstring) | 4 |
| `src/mcp_tools_py/refactoring/rope_cli.py` (module docstring) | 4 |
| `docs/architecture/architecture.md` | 4 |
| `docs/upgrade-notes.md` | 4 |
| `tests/mcp_tools_py_manual/TEST_PLAN.md` | 4 |

`tests/test_code_checker_pytest/test_integration_report_flags.py` needs no edit:
it imports `_tool` from `test_integration_marker_hint.py`.

## Steps

1. Test capture helper (no behaviour change).
2. Async offload, per-key locks, busy reply, cancellation in `GuardedMCP`.
3. Generated wait-limit line in locked tools' descriptions.
4. Docstring corrections and documentation.

## Out of scope (from the issue)

CPU contention, two servers on one project, killing cancelled calls, jedi
timeout, reader/writer serialisation, jedi spawn handle race on Windows.
