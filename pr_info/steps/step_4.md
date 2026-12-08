# Step 4 — Docstring corrections and documentation

## LLM prompt

> Read `pr_info/steps/summary.md` (sections 1–6), then implement
> `pr_info/steps/step_4.md`: correct the rope docstrings and update the
> architecture doc, upgrade notes and manual test plan. Prose only — no
> behaviour change, no new tests. Run pylint, mypy and pytest
> (`markers=["not integration"]` suffices, since only docstrings change) — all
> must pass. Format, then commit as one commit.

## WHERE

- `src/mcp_tools_py/refactoring/rope_tools.py` — `_run_rope_subprocess` docstring
- `src/mcp_tools_py/refactoring/__init__.py` — `RefactoringTools._register_rope_tools` docstring
- `src/mcp_tools_py/refactoring/rope_cli.py` — module docstring (lines 3–4)
- `docs/architecture/architecture.md` — `utils/mcp_protocols.py` bullet in "Module Overview"
- `docs/upgrade-notes.md` — new entry at the top
- `tests/mcp_tools_py_manual/TEST_PLAN.md` — "Execution Order" table

## WHAT

### Docstrings (all three)

Remove:
- the claim that the subprocess avoids blocking the event loop / stdio pipes;
- the "Neither multiprocessing.Process nor anyio.to_thread.run_sync() solved
  this…" sentence and its `func_metadata lines 92-95` citation;
- the sentence that Windows child processes inherit the server's handles.

State instead: rope runs in a subprocess so a timeout can kill it (a thread
can't be killed) and rope's project state stays out of the server process.
Keep the `stdin=DEVNULL` / file-based stdout / `execute_command` pattern note in
`_run_rope_subprocess`.

### `docs/architecture/architecture.md`

Extend the `utils/mcp_protocols.py` bullet: `GuardedMCP` registers each tool as
an `async` wrapper that runs the sync tool in a worker thread
(`asyncio.to_thread`), so a long call no longer blocks other requests; per-key
`threading.Lock`s taken inside the thread (`TOOL_LOCK_KEYS`: own name by
default, groups `project-writes` and `jedi`, `get_library_source` /
`search_library_files` / `sleep` unlocked); a call waiting more than
`LOCK_WAIT_SECONDS` (10 s) returns a busy reply naming the running tool; locked
tools' descriptions get a generated line saying so.

### `docs/upgrade-notes.md`

New first entry, after the `---` under the intro, followed by `---`:

```markdown
## Tools run in parallel; a second call of a busy tool gets a busy reply (#317)

Tool calls no longer queue behind each other: each runs in a worker thread, so
a quick `run_ruff_check` returns while `run_pytest_check` is still running.
Calls of the same tool — or of the same group (`project-writes`:
`run_format_code`, `run_ruff_fix`, `move_symbol`, `move_module`,
`rename_symbol`; `jedi`: `list_symbols`, `find_references`) — still run one at
a time. A call that would have queued behind a running one now waits at most
10 s, then returns `<tool> is already running in this server (started … ago);
retry when it finishes.` instead of waiting. `get_library_source`,
`search_library_files` and `sleep` are never locked.
```

### `tests/mcp_tools_py_manual/TEST_PLAN.md`

- Row **1. Read-only**: side-effects cell becomes
  `None — safe to run in any order; can run in parallel`.
- Row **2. Dry-run mutations**: unchanged ("Run sequentially, not in
  parallel." stays — rename/move_symbol/move_module share the `project-writes`
  lock, so a parallel dry run longer than 10 s would get a busy reply).

## HOW / ALGORITHM / DATA

Not applicable — text edits only. Comments and docstrings describe what the
code does and why, not which issue changed it.
