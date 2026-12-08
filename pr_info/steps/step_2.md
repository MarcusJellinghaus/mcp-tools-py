# Step 2 — Async offload, per-key locks, busy reply, cancellation

## LLM prompt

> Read `pr_info/steps/summary.md` (sections 1–4), then implement
> `pr_info/steps/step_2.md`. Write the tests first (`tests/test_output_guard.py`
> changes and new `tests/test_tool_concurrency.py`), then change `GuardedMCP` in
> `src/mcp_tools_py/utils/mcp_protocols.py`. Do not touch registrars or the
> `tool()` call sites. Do not add the docstring line (step 3). Run pylint, mypy
> and the **full** pytest suite — all must pass. Format, then commit as one commit.

## Precondition

Step 1 is merged: tests capturing tools use `tests/_tool_capture.py`. If a test
outside this step's files fails with an un-awaited coroutine, migrate it to the
helper as in step 1.

If, with the implementation in place, the slow/fast acceptance test still
shows the fast call finishing after the slow one, write one line to
`pr_info/.blocked.txt` and stop (installed mcp serialises requests).

## WHERE

- `src/mcp_tools_py/utils/mcp_protocols.py`
- `tests/test_output_guard.py`
- New: `tests/test_tool_concurrency.py`

## WHAT

```python
# src/mcp_tools_py/utils/mcp_protocols.py  (new / changed names)
logger = logging.getLogger(__name__)

LOCK_WAIT_SECONDS: float = 10.0
LOCK_KEY_ATTR = "__lock_key__"
# Tool name -> lock key; tools not listed use their own name; None = unlocked.
TOOL_LOCK_KEYS: dict[str, str | None] = {
    "run_format_code": "project-writes", "run_ruff_fix": "project-writes",
    "move_symbol": "project-writes", "move_module": "project-writes",
    "rename_symbol": "project-writes",
    "list_symbols": "jedi", "find_references": "jedi",
    "get_library_source": None, "search_library_files": None, "sleep": None,
}

def _busy_message(tool: str | None, elapsed: float) -> str: ...

class ToolDecorator(Protocol):
    def __call__(self, func: Callable[..., Any]) -> Callable[..., Any]: ...

class GuardedMCP:
    def __init__(self, mcp: FastMCPProtocol) -> None:
        self._mcp = mcp
        self._locks: dict[str, threading.Lock] = {}
        self._holders: dict[str, tuple[str, float]] = {}
    def tool(self) -> ToolDecorator: ...
```

Remove the `T` TypeVar (unused after the retype).

## HOW

- Imports: stdlib only (`asyncio`, `functools`, `logging`, `threading`,
  `time`). No `anyio` import in `src`.
- `LOCK_WAIT_SECONDS` is read as a module global at call time, so tests patch
  `mcp_protocols.LOCK_WAIT_SECONDS`.
- The existing sync `guarded` function (`guard_output` over the tool) stays
  as is; the async wrapper is new and wraps it.
- Comments in the code state the two non-obvious constraints: the wrapper must
  itself be `async def` (FastMCP's `inspect.iscoroutinefunction` doesn't follow
  `__wrapped__`); the lock is a `threading.Lock` taken inside the thread so a
  cancelled call's still-running thread keeps holding it.

## ALGORITHM

```
decorator(func): name = func.__name__; key = TOOL_LOCK_KEYS.get(name, name)
    guarded = existing sync guard wrapper; if key: self._locks.setdefault(key, threading.Lock())
    locked_call(cancelled, args, kwargs):   # runs in worker thread
        log debug "waiting for lock %s"; if not lock.acquire(timeout=LOCK_WAIT_SECONDS):
            h = self._holders.get(key); msg = _busy_message(h[0], monotonic()-h[1]) if h else _busy_message(None, 0); log info; return msg
        try: if cancelled.is_set(): log debug "%s skipped: cancelled while waiting for lock %s"; return ""  # nobody receives it
             self._holders[key] = (name, monotonic()); try: return guarded(*a, **kw) finally: self._holders.pop(key, None)
        finally: lock.release()
    async wrapper (functools.wraps(func)): key None → await to_thread(guarded); else event = Event();
        try: return await to_thread(locked_call, event, args, kwargs) except CancelledError: event.set(); log debug "%s cancelled"; raise
    setattr GUARD_ATTR True, LOCK_KEY_ATTR key on wrapper; return register(wrapper)
```

`_busy_message(tool, elapsed)`:

```
if tool is None: return "A call sharing this tool's lock is already running in this server; retry when it finishes."
started = f"{int(elapsed)} s" if elapsed < 60 else f"{int(elapsed // 60)} min"
return f"{tool} is already running in this server (started {started} ago); retry when it finishes."
```

## DATA

- Busy reply: plain `str` (no exception). All 16 locked tools return `str`.
- Lock registry: `_locks[key]` → `threading.Lock`; `_holders[key]` →
  `(tool_name, time.monotonic() at acquire)`, absent when free.
- Wrapper attributes: `GUARD_ATTR = True`, `LOCK_KEY_ATTR = key | None`.
- Debug log records (exact text, used as test sync points):
  `waiting for lock <key>`, `<tool> cancelled`,
  `<tool> skipped: cancelled while waiting for lock <key>`.

## Tests first

### `tests/test_output_guard.py`

- `test_every_registered_tool_is_guarded` (real `ToolServer`), extend:
  - 19 tools; each `tool.fn` carries `GUARD_ATTR` and
    `inspect.iscoroutinefunction(tool.fn)`;
  - each `tool.fn` has `LOCK_KEY_ATTR`; value is `None` exactly for
    `{"get_library_source", "search_library_files", "sleep"}`, else a `str`;
  - every name in `TOOL_LOCK_KEYS` is a registered tool;
  - members of `project-writes` and `jedi` asserted as sets;
  - every locked tool: `inspect.signature(tool.fn, eval_str=True).return_annotation is str`.
- `test_guard_bounds_string_results_and_passes_dicts`: call registered
  functions via `sync_tool` from `tests/_tool_capture.py`; replace the direct
  `data()` call by `sync_tool(data)()`.
- `_busy_message` unit tests: `("run_pytest_check", 42.9)` → `started 42 s ago`;
  `(…, 59.9)` → `59 s`; `(…, 60.0)` → `1 min`; `(…, 200.0)` → `3 min`;
  `(None, 0.0)` → generic line, no tool name.

### New `tests/test_tool_concurrency.py`

All tests `@pytest.mark.asyncio async def` (no `asyncio.run` helper). Build a
real `FastMCP("test")`, wrap in `GuardedMCP`, register fake sync tools with
`@guarded.tool()`, open
`mcp.shared.memory.create_connected_server_and_client_session(fastmcp)`.
Fakes block on `threading.Event.wait(timeout=5)` (bounded: under the old
behaviour the event loop itself blocks). Set every event in `finally` (Python
3.11 joins executor threads without timeout at loop teardown). Poll
`threading.Event`s / `caplog.records` with `await anyio.sleep(0.01)` inside
`anyio.fail_after(5)`. Cancel tests need
`caplog.set_level(logging.DEBUG, logger="mcp_tools_py.utils.mcp_protocols")`.

1. **Slow and fast in flight:** fake `slow_tool` sets `started`, waits on
   `release`, appends `"slow"` to `order`; fake `fast_tool` appends `"fast"`.
   Start slow in a task group, wait for `started`, then
   `with anyio.fail_after(5): await session.call_tool("fast_tool", {})`; set
   `release`; assert `order == ["fast", "slow"]`.
2. **Same key → busy:** patch `LOCK_WAIT_SECONDS` to `0.1`. Two calls of
   `slow_tool`: start the first in a task group and wait for its `started`
   event before sending the second; set `release` in `finally` so a failing
   assertion cannot leave the thread hanging. The second result text matches
   `slow_tool is already running in this server \(started \d+ s ago\); retry when it finishes\.`
2b. **Shared group → busy names the holder:** patch `LOCK_WAIT_SECONDS` to
   `0.1`. Fakes registered under `move_symbol` (A: sets `started`, waits on
   `release`) and `rename_symbol` (B), both in `project-writes`. Start A in a
   task group, wait for `started`, call B; set `release` in `finally`. B's
   result matches
   `move_symbol is already running in this server \(started \d+ s ago\); retry when it finishes\.`
   and does not contain `rename_symbol is already running`.
3. **Unlocked overlap:** fake registered under the name `sleep` (unlocked) that
   calls `barrier.wait()` on `threading.Barrier(2, timeout=5)` and returns
   `"ok"`; two concurrent calls both return `"ok"` (neither busy).
4. **Cancelled call keeps its lock:** `await session.list_tools()` first (so
   `call_tool` sends no hidden `list_tools`), read `rid = session._request_id`,
   start `call_tool("slow_tool")` in a task that expects `McpError`; wait for
   `started`; `await session.send_notification(types.ClientNotification(types.CancelledNotification(params=types.CancelledNotificationParams(requestId=rid))))`;
   poll caplog for `slow_tool cancelled`; with `LOCK_WAIT_SECONDS` patched to
   `0.1`, a second `call_tool("slow_tool")` returns the busy text; set
   `release` (in `finally`) and poll until the first call's worker thread has
   finished (e.g. a `finished` event the fake sets on exit); a third
   `call_tool("slow_tool")` (its `release` already set) then runs normally —
   its result is the fake's return value, not the busy text. This shows the
   lock is freed when the thread finishes.
5. **Cancel while waiting:** `LOCK_WAIT_SECONDS` patched to `5`. Call A of
   `slow_tool` holds the lock (counter of runs). Read `rid` as in 4, start call
   B; poll caplog until two `waiting for lock slow_tool` records exist; cancel
   B; poll for `slow_tool cancelled`; set `release`; poll for
   `slow_tool skipped: cancelled while waiting for lock slow_tool`; assert the
   fake ran exactly once.

Verify notification class names against the installed SDK with
`get_library_source("mcp.types.CancelledNotification")` if construction fails.
