# Step 3 — Path check helper; pylint and mypy tools

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md` exactly.
> Write the tests first, then the code. One commit for this step.

## Goal

A shared check refuses caller-named paths that don't exist, an empty list and an empty
string. `run_pylint_check` and `run_mypy_check` raise `ToolFailure` for every "could
not run" case; findings and syntax errors stay normal replies.

## WHERE

- New: `src/mcp_tools_py/utils/target_paths.py`, `tests/test_target_paths.py`,
  `tests/test_is_error/test_check_rows.py`
- Modified: `src/mcp_tools_py/checker_tools/pylint_tool.py`,
  `src/mcp_tools_py/checker_tools/mypy_tool.py`,
  `src/mcp_tools_py/code_checker_pylint/reporting.py` (`get_pylint_prompt`),
  `src/mcp_tools_py/code_checker_mypy/reporting.py` (`get_mypy_prompt`)

## WHAT

```python
# utils/target_paths.py
def check_named_paths(
    project_dir: str,
    paths: list[str] | None,
    arg_name: str,
    *,
    folders_only: bool = False,
) -> None:
    """Refuse caller-named paths that cannot be used.

    Raises:
        ToolFailure: empty list, an empty/blank entry, or an entry that does not
            exist (with folders_only: is not a folder).
    """
```

`get_pylint_prompt(...) -> tuple[str | None, str | None]` keeps its signature but
raises `ToolFailure` instead of returning `"Pylint analysis failed: …"`.
`get_mypy_prompt(...) -> str | None` keeps its signature but raises instead of
returning `f"{MYPY_FAILURE_PREFIX} {result.error}"`.

## HOW

- `check_named_paths` imports `ToolFailure` from `mcp_tools_py.utils.tool_wrapper`.
  Relative entries resolve against `project_dir`; absolute paths and paths outside the
  project are allowed (`os.path.join` keeps an absolute entry).
- Both tools, in this order: availability → `check_named_paths(project_dir,
  target_directories, "target_directories")` → `resolve_target_directories` →
  timeout. Each early `return <text>` becomes `raise ToolFailure(<text>)`
  (`context.unavailable_message(...)`, the resolve error string, `f"Error: {exc}"`).
- Both tools: add `except ToolFailure: raise` before the existing
  `except Exception` (which logs and re-raises).
- `get_pylint_prompt`: on `pylint_results.error is not None` raise
  `ToolFailure("\n\n".join(filter(None, [workers_note, f"Pylint analysis failed: {error}"])))`
  so the workers note is kept.
- `get_mypy_prompt`: on `result.error is not None` raise `ToolFailure(f"{MYPY_FAILURE_PREFIX} {result.error}")`.
- Update both tools' docstring `Returns:` ("Formatted result.") and add `Raises:
  ToolFailure: the check could not run.`
- `get_pylint_results` and `run_mypy_check` (shared with the toolkit) are not changed.

## ALGORITHM

```
check_named_paths(project_dir, paths, arg_name, folders_only):
    if paths is None: return
    if not paths: raise ToolFailure(f"Error: {arg_name} must not be empty; omit it to use the defaults.")
    if any(not p.strip() for p in paths): raise ToolFailure(f"Error: {arg_name} contains an empty entry.")
    test = os.path.isdir if folders_only else os.path.exists
    missing = [p for p in paths if not test(os.path.join(project_dir, p))]
    if missing and folders_only:
        raise ToolFailure(f"Error: {arg_name} not found or not a folder: {', '.join(missing)}; name a folder path (package names are not accepted).")
    if missing: raise ToolFailure(f"Error: {arg_name} not found: {', '.join(missing)}")
```

## DATA

No new types.

## TESTS (write first)

- `tests/test_target_paths.py`: `None` passes; `[]` → raises; `[""]`, `["  "]` → raises;
  existing folder, existing file, absolute path, path outside the project pass;
  missing entry → raises naming it; `folders_only=True` with a file → raises with
  "not found or not a folder: <entry>; name a folder path (package names are not
  accepted)."
- `tests/test_is_error/test_check_rows.py` (via `call_tool` on a `tmp_path` project with
  `src/pkg/__init__.py` and a `pyproject.toml`):
  - pylint/mypy with `target_directories=["missing"]`, `[]`, `[""]` → true;
  - mypy on a file with a type error → false; mypy on a file with a syntax error →
    false (real mypy; proves `MypyResult.error` stays `None` for exit 2 with a syntax
    error; if it does not, write one line to `pr_info/.blocked.txt` and stop);
  - pylint with an unknown option in `extra_args` → true (real pylint);
  - mypy with `timeout_seconds=0` → true.
- Existing tests asserting the old texts: `tests/test_checker_tools_pylint.py`,
  `tests/test_checker_tools.py` (mypy parts), `tests/test_code_checker_pylint/`,
  `tests/test_code_checker_mypy/`, `tests/test_code_checker_pylint_main.py`,
  `tests/test_tool_availability/test_handler_short_circuit.py`,
  `tests/test_server_params.py`, `tests/test_target_directories_call_sites.py` →
  `pytest.raises(ToolFailure)` (mock registration) or `ToolError` (through
  `ToolServer`); fixtures that name folders create them.
- Slow or integration tests: none.
