# Step 3 — Generated wait-limit line in locked tools' descriptions

## LLM prompt

> Read `pr_info/steps/summary.md` (section 5), then implement
> `pr_info/steps/step_3.md`. Write the test in `tests/test_output_guard.py`
> first, then extend the decorator in `src/mcp_tools_py/utils/mcp_protocols.py`.
> No hand-written line in any registrar. Run pylint, mypy and the full pytest
> suite — all must pass. Format, then commit as one commit.

## WHERE

- `src/mcp_tools_py/utils/mcp_protocols.py`
- `tests/test_output_guard.py`

## WHAT

```python
def _lock_doc_line(name: str, key: str) -> str:
    """The description line telling clients how calls under `key` are serialised."""

def _append_paragraph(doc: str | None, line: str) -> str:
    """`doc` with `line` appended as its own paragraph, in the docstring's indentation."""
```

## HOW

- In `GuardedMCP.tool()`'s decorator, after `functools.wraps(func)` and only
  when `key is not None`:
  `wrapper.__doc__ = _append_paragraph(wrapper.__doc__, _lock_doc_line(name, key))`
  — before `register(wrapper)` (FastMCP reads `fn.__doc__` at registration).
- Built from `TOOL_LOCK_KEYS` and `LOCK_WAIT_SECONDS` at decoration time.

## ALGORITHM

```
_lock_doc_line(name, key):
    members = sorted(n for n, k in TOOL_LOCK_KEYS.items() if k == key) or [name]
    return (f"Calls of {', '.join(members)} run one at a time in this server; a call that waits "
            f"more than {LOCK_WAIT_SECONDS:g} s for a running one returns a busy message instead.")
_append_paragraph(doc, line):
    if not doc: return line
    tail = doc.rsplit("\n", 1)[-1]; indent = tail if tail.isspace() else ""   # indentation before closing quotes
    return f"{doc.rstrip()}\n\n{indent}{line}\n{indent}"
```

## DATA

- Example for `run_ruff_fix` (tool defined inside a module-level `register`, docstring body indent 8):
  `"...\n\n        Calls of move_module, move_symbol, rename_symbol, run_format_code, run_ruff_fix run one at a time in this server; a call that waits more than 10 s for a running one returns a busy message instead.\n        "`
- Own-name key, e.g. `run_pytest_check`: `Calls of run_pytest_check run one at a time …`.

## Tests first — `tests/test_output_guard.py`

1. Real `ToolServer(tmp_path)`, `LOCK_WAIT_SECONDS` unpatched: every tool with
   a non-`None` lock key has a description containing
   `"run one at a time in this server"` and `"more than 10 s"`; the three
   unlocked tools' descriptions contain neither.
2. `run_ruff_fix`'s line names all five `project-writes` members;
   `list_symbols`'s line names `find_references` and `list_symbols`.
3. `_append_paragraph` unit tests:
   - nested-style doc `"Summary.\n\n        Returns:\n            x.\n        "` →
     ends with `"x.\n\n        <line>\n        "` (own paragraph, same indent);
   - `None` → `<line>`;
   - one-line doc `"Summary."` → `"Summary.\n\n<line>\n"`.
