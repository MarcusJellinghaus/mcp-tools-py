# Step 12 — Documentation

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_12.md` exactly.
> Docs only; one commit for this step.

## Goal

The docs state the `isError` rule and describe the new modules and behaviour changes.
Tool docstrings were updated in their own steps; this step checks none was missed.

## WHERE

- `docs/architecture/output-conventions.md`
- `docs/architecture/architecture.md`
- `docs/upgrade-notes.md`
- `INSTALL.md`, `tests/mcp_tools_py_manual/TEST_PLAN.md` — only where they describe a
  busy reply, an error text, or `{"error": …}`

## WHAT / HOW

- `output-conventions.md`: new section "Errors (`isError`)":
  - the rule (`false`: the tool worked and found problems in the code; `true`: tool
    error, wrong configuration, wrong argument, a run that lacks what was asked for,
    partly applied changes, busy);
  - tools raise `ToolFailure`; `GuardedMCP` bounds its message with `guard_output`
    (head and tail, `GUARD_HINT`), then `wrap_tool` turns it into `ToolError`
    (`max_error_chars = GUARD_CHARS`); any other exception is converted the same way;
  - code shared with the toolkit never raises; it reports through result fields;
  - the guard's line limit `GUARD_LINE_CHARS` and why it is above `LINE_CHARS`.
- `architecture.md`:
  - "four shim modules" → six, adding `utils/tool_wrapper.py` and `utils/text_limit.py`
    (module overview, dependency rules, `.importlinter` paragraph);
  - `utils/mcp_protocols.py` entry: `wrap_tool` registration, `error_class` passed by
    `server.py`, busy is an error;
  - new `utils/target_paths.py` entry (`check_named_paths`);
  - `utils/report_budget.py` entry: `bound_text` wraps the shared one;
  - `code_checker_pytest` entry: `run_is_tool_error` in `verdict.py`;
  - refactoring entry: the rope child's `status` (`done`/`refused`/`failed`);
  - bump "Last Updated".
- `upgrade-notes.md`, new entry at the top, "Tools report 'could not run' as MCP errors
  (#360)":
  - replies that report a tool problem now arrive with `isError: true`, prefixed by
    `Error executing tool <name>: `; texts are otherwise unchanged;
  - busy replies are errors;
  - `search_library_files` errors are MCP errors, no longer `{"error": …}`;
  - `target_directories` entries that don't exist, an empty list or an empty string
    are refused by every tool (deptry: folders only);
  - `coverage_source` with `coverage=True` must name existing folders; package names
    such as `["pkg"]` are refused;
  - `coverage=True` runs that passed or used `--collect-only` without coverage data are
    errors; failing runs without data are not;
  - `move_module` reports a file it did not move as an error;
  - `PythonToolkit` statuses are unchanged; some `fix_text` gains the "Output was cut"
    hint when only a long line was shortened;
  - MCP tool replies within budget whose only cut is one shortened long line now also
    end with their hint (e.g. `PROBLEMS_HINT`, lint-imports' `_CONTRACT_HINT`), not only
    toolkit `fix_text`.
- Search `src/` docstrings for "error message", "busy message" and `{"error"`; fix any
  left over.

## ALGORITHM

None.

## DATA

None.

## TESTS

- None new. Tests that read docs or docstrings (e.g. lock doc line tests in
  `tests/test_tool_concurrency.py`) must still pass.
- Slow or integration tests: none.
