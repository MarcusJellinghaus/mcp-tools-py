# Step 10 — Jedi tools (`list_symbols`, `find_references`)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_10.md` exactly.
> Write the tests first, then the code. One commit for this step.

## Goal

`list_symbols` and `find_references` raise `ToolFailure` when they cannot deliver: file
not found, unusable environment, analysis error, symbol not found. "No symbols found"
and "No references found" stay normal replies.

## WHERE

- Modified: `src/mcp_tools_py/refactoring/jedi_tools.py`,
  `src/mcp_tools_py/refactoring/__init__.py` (docstrings only),
  `tests/test_is_error/test_refactoring_rows.py` (new rows)

## WHAT

```python
def list_symbols(project_dir: Path, file_path: str, interpreter: str) -> str: ...
def find_references(project_dir: Path, file_path: str, symbol_name: str, interpreter: str) -> str: ...
```

Signatures unchanged (tool-only helpers); each `return f"Error…"` / `"Symbol '…' not
found…"` becomes `raise ToolFailure(<same text>)`.

## HOW

- `ToolFailure` from `mcp_tools_py.utils.tool_wrapper`.
- `_get_project` keeps returning `(project, error)` (its cache stays as it is); the
  callers raise `ToolFailure(error)`.
- The `except Exception` blocks around jedi calls raise `ToolFailure(<current text>) from exc`.
- Docstrings: `Returns:` listing; `Raises: ToolFailure`.

## ALGORITHM

```
if not abs_path.exists(): raise ToolFailure(f"Error: file not found: {file_path}")
project, error = _get_project(...)
if error is not None: raise ToolFailure(error)
try: names = ...
except Exception as exc: raise ToolFailure(f"Error analyzing {file_path}: {exc}") from exc
```

## DATA

No new types.

## TESTS (write first)

- `tests/test_refactoring/test_jedi_tools.py`: missing file, unusable interpreter,
  unknown symbol, patched jedi raising → `pytest.raises(ToolFailure)` with the same
  texts; empty module → "No symbols found…" returned; unused symbol → "No references
  found…" returned.
- `tests/test_refactoring/test_refactoring_tools.py`: old error-text asserts →
  `pytest.raises(ToolFailure)`.
- `tests/test_is_error/test_refactoring_rows.py`: `list_symbols` on a module → false;
  on an empty module → false; missing file → true; `find_references` unknown symbol →
  true; known symbol → false.
- Slow or integration tests: none.
