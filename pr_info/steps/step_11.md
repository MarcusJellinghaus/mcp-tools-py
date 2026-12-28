# Step 11 — Library tools (`get_library_source`, `search_library_files`)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_11.md` exactly.
> Write the tests first, then the code. One commit for this step.

## Goal

Both tools raise `ToolFailure` when they could not deliver. `search_library_files` no
longer returns `{"error": …}`. Delivered source, also when cut at `max_lines`, and
search results (also empty ones) stay normal replies.

## WHERE

- Modified: `src/mcp_tools_py/utils/target_scripts/probe.py`,
  `src/mcp_tools_py/inspect_library.py`, `src/mcp_tools_py/library_search.py`
- New: `tests/test_is_error/test_library_rows.py`

## WHAT

```python
# probe.py (stdlib only; target-scripts-stdlib-only contract)
SOURCE_NOT_FOUND = 3   # exit code of `source` when no source can be delivered

def _resolve_source(import_path: str, max_lines: int) -> str:
    """... Raises: LookupError: module or attribute not found, or no inspectable source."""
```

`_get_library_source(import_path, max_lines, interpreter) -> str` raises `ToolFailure`.
`search_library_files(...) -> dict[str, Any]` keeps its annotation (structured output
stays unwrapped) and raises `ToolFailure`.

## HOW

- `probe.py`: the three "cannot deliver" returns of `_resolve_source` (module not
  found, attribute not found with the symbol list, source not available) become
  `raise LookupError(<same text>)`. In `main`, the `source` branch catches
  `LookupError`, writes the message to stdout (UTF-8, as today) and returns
  `SOURCE_NOT_FOUND`.
- `inspect_library._get_library_source`: `max_lines < 1`, timeout, execution error →
  `raise ToolFailure(<current text>)`; `return_code == 3` →
  `raise ToolFailure(result.stdout)`; other non-zero → `raise ToolFailure(<current
  "Error resolving … (exit N): …" text>)`. Define `_SOURCE_NOT_FOUND = 3` locally
  (inspect_library may not import the probe module as a library).
- `library_search.search_library_files`: `resolution.error`, "not a directory", and the
  `ValueError` from `search_in_directory` → `raise ToolFailure(<same text>)`.
- Docstrings: `get_library_source` gets `Returns:`/`Raises:`; `search_library_files`
  `Returns:` "The search_in_directory result dict (always carrying `scope_root`)." plus
  `Raises: ToolFailure`.

## ALGORITHM

```
result = run_probe(interpreter, "source", import_path, str(max_lines), timeout_seconds=...)
if result.timed_out: raise ToolFailure(...)
if result.execution_error: raise ToolFailure(...)
if result.return_code == _SOURCE_NOT_FOUND: raise ToolFailure(result.stdout)
if result.return_code != 0: raise ToolFailure(f"Error resolving '{import_path}' (exit {rc}): {detail}")
return result.stdout
```

## DATA

Probe exit codes: 0 source, 3 not deliverable, 2 usage.

## TESTS (write first)

- `tests/test_probe_script.py`: `source` of a missing module, a missing attribute, a
  built-in without source → exit 3 with the message on stdout; a real symbol → exit 0.
- `tests/test_inspect_library.py`: each failure path → `pytest.raises(ToolFailure)`;
  `max_lines=0` → raises; truncated source → returned.
- `tests/test_library_search.py`: unknown scope, invalid glob → `pytest.raises(ToolFailure)`
  (or `ToolError` where the test builds a `ToolServer`); no matches → returned dict.
- `tests/test_tool_output_schema.py`: unchanged, must pass.
- `tests/test_is_error/test_library_rows.py`: `get_library_source("json.JSONEncoder")` →
  false; `"json.NoSuchThing"` → true; `"no_such_module_xyz"` → true;
  `search_library_files(scope="json", glob="*.py")` → false;
  `scope="no_such_module_xyz"` → true; `glob="#comment"` → true.
- Slow or integration tests: none.
