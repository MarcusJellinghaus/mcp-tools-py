# Summary: check_instructions — don't ask for pylint after every change (#321)

## Goal

`PythonToolkit.prompt_fragments()["check_instructions"]` currently says
"Run pylint, mypy and pytest via the MCP tools. At full depth, also run the
other checkers, including deptry." mcp-coder puts this text into its
implementation, finalisation and CI-fix prompts and its system prompt, so the
model runs pylint and the full test suite after every sub-task (~97% of those
pylint runs find nothing).

The new rules:

- **Per change:** mypy, ruff and pytest.
- **pytest:** while working, only the tests of the changed modules, passed as
  **relative** test-file paths in `extra_args` (an absolute path is ignored for
  path detection, so the whole suite runs, see
  `src/mcp_tools_py/code_checker_pytest/utils.py`). The full unit suite once
  before you finish; after a failure, re-run only the failed and changed tests.
- **pylint:** only when a check gate or CI reports a pylint finding, or when
  the issue or the user asks for it. A check list in a plan step or tracker
  sub-task does not count as asking.

## Architectural / design changes

None in code structure. This is a text change to one prompt fragment plus the
docs that describe this repo's own check workflow.

- `check_instructions` stays a static string. It gives no depth wording and
  makes no claims about gates ("final gate", `implement_final`), because the
  same text fills prompts that run *after* mcp-coder's final gate and serves
  any project.
- Tools are named by bare name (`run_mypy_check`, …), not
  `mcp__<server>__<tool>`, so the text works for Claude and Copilot.
- Unchanged on purpose: `llm_permissions` (pinned by
  `_EXPECTED_PERMISSIONS` in `tests/test_toolkit.py`; the model may still call
  pylint to verify a reported finding), `check_instructions.unattended`,
  `fix.check`, `fix.test`, the check/test bindings, CI.
- Not touched: `.claude/knowledge_base/python.md` (deployed copy of mcp_coder's
  file, replaced by hand later).

## Files modified

| File | Step | Change |
|------|------|--------|
| `src/mcp_tools_py/toolkit.py` | 1 | New `check_instructions` string in `prompt_fragments()` |
| `tests/test_toolkit.py` | 1 | New test `TestPromptFragments.test_check_instructions_rules` |
| `docs/upgrade-notes.md` | 1 | New top entry for #321 |
| `.claude/CLAUDE.md` | 2 | "Code quality checks": per-change list, pytest rule, pylint rule, recipes |
| `CONTRIBUTING.md` | 2 | Per-change list without pylint, plus ruff; pylint under "Before Submitting" |
| `docs/architecture/architecture.md` | 2 | "Quality Gates" convention line |

No files or folders are created (besides these plan files) or deleted.

## Steps

1. [step_1.md](./step_1.md): toolkit fragment + test + upgrade note (one commit)
2. [step_2.md](./step_2.md): this repo's own check-workflow docs: CLAUDE.md,
   CONTRIBUTING.md, architecture.md (one commit)
