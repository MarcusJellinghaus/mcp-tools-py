# Step 1 — Text-limit shim, `bound_text` wrapper, guard line allowance

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` exactly.
> Write the tests first, then the code. One commit for this step.

## Goal

`utils/report_budget.bound_text` calls the shared `mcp_coder_utils.text_limit.bound_text`
through a new shim. `guard_output` no longer shortens a line that a tool already
shortened. No tool changes its error behaviour in this step.

## WHERE

- New: `src/mcp_tools_py/utils/text_limit.py`
- Modified: `src/mcp_tools_py/utils/report_budget.py`, `.importlinter`,
  `.claude/CLAUDE.md` (shim table), `tests/test_shim_reexports.py`,
  `tests/test_report_budget.py`

## WHAT

```python
# utils/text_limit.py
"""Re-export shim over mcp_coder_utils.text_limit."""
from mcp_coder_utils.text_limit import bound_text
__all__ = ["bound_text"]
```

```python
# utils/report_budget.py
GUARD_LINE_CHARS = LINE_CHARS + 40  # room for a tool's own " [line truncated: N chars]"

def bound_text(
    text: str,
    max_lines: int = TOOL_LINES,
    max_chars: int = TOOL_CHARS,
    hint: str | None = None,
    keep: Literal["both", "tail"] = "both",
) -> str: ...            # same signature as today

def guard_output(text: str) -> str: ...
```

## HOW

- `report_budget` imports `from mcp_tools_py.utils.text_limit import bound_text as _shared_bound_text`.
- Delete the local `_cap_line`, `_odd_fences`, `_fenced`, `_FENCE` and the body of
  `bound_text`; keep the signature and the docstring (update the `Returns` text: the
  hint is also added when only a line was shortened).
- `.importlinter` → `mcp_coder_utils_isolation` → `ignore_imports`: add
  `mcp_tools_py.utils.text_limit -> mcp_coder_utils`.
- `.claude/CLAUDE.md` shim table: add row `Text bounding (bound_text) | mcp_tools_py.utils.text_limit`
  (the repo's own defaults: `mcp_tools_py.utils.report_budget.bound_text`).

## ALGORITHM

```
bound_text(text, max_lines, max_chars, hint, keep):
    return _shared_bound_text(text, max_lines, max_chars,
                              line_chars=LINE_CHARS, hint=hint, keep=keep)
guard_output(text):
    return _shared_bound_text(text, GUARD_LINES, GUARD_CHARS,
                              line_chars=GUARD_LINE_CHARS, hint=GUARD_HINT)
```

## DATA

No new types. `GUARD_LINE_CHARS: int` constant.

## TESTS (write first)

- `tests/test_shim_reexports.py`: `mcp_tools_py.utils.text_limit.bound_text is
  mcp_coder_utils.text_limit.bound_text`.
- `tests/test_report_budget.py`:
  - a line of `LINE_CHARS + 100` chars passed through `bound_text` and then
    `guard_output` comes out of `guard_output` unchanged, without `GUARD_HINT`;
  - a text within budget whose only change is one shortened line now ends with the
    given hint (shared behaviour); adjust existing tests that asserted the old
    "joined without hint" result;
  - existing head/tail, fence and marker tests still pass unchanged.
- Toolkit tests whose `fix_text` changes only by the added hint
  (e.g. `tests/test_toolkit_fix_text_budget.py`): update the expected text; statuses
  must not change.
- MCP tool tests whose expected reply has one shortened long line within budget
  (replies built with `report_budget.bound_text` and a hint, e.g. `PROBLEMS_HINT` in
  `tests/test_code_checker_pytest/`, `_CONTRACT_HINT` in
  `tests/test_code_checker_lint_imports/test_output_budget.py`): update the expected
  text to end with that hint; nothing else in the reply changes.
- Slow or integration tests: none.
