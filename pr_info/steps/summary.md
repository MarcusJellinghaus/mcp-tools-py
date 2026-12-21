# Summary: check_instructions — run only fast and relevant integration tests (#323)

## Goal

The `check_instructions` prompt fragment of `PythonToolkit` tells sessions to
test the changed modules and run the full unit suite. It does not tell them to
skip integration tests unrelated to the change, so sessions run them, and full
runs dominate session time. The new text asks, while working, for the fast (unit)
tests of the changed modules plus only the slow or integration tests relevant to
the change, and leaves all other slow or integration tests to a later stage.

## Architectural / design changes

None. This is a text-only change:

- `PythonToolkit.prompt_fragments()` still returns the same keys; only the
  value of `check_instructions` changes.
- The pylint sentence is unchanged.
- `check_instructions.unattended`, `fix.check`, `fix.test` and
  `llm_permissions` are unchanged.
- The wording keeps "full … suite" ("the full fast (unit) suite"). mcp_coder's
  CI Fix and Review Implementation Reviewer prompts override the fragment with
  "Do not run the full test suite …", and that override keeps matching, so
  mcp_coder needs no change.
- Vocabulary ("slow or integration tests", "fast (unit) tests") matches
  MarcusJellinghaus/mcp_coder#1944, which this issue blocks.

## Files modified

| File | Change |
|------|--------|
| `src/mcp_tools_py/toolkit.py` | Replace the `check_instructions` string in `PythonToolkit.prompt_fragments` |
| `tests/test_toolkit.py` | Add two phrase assertions to `TestPromptFragments::test_check_instructions_rules` |
| `docs/architecture/architecture.md` | Quality Gates line: "full unit suite" → "full fast (unit) suite" |
| `docs/upgrade-notes.md` | New entry for #323 above the #346 entry |

No files or folders are created besides these plan files.

## Steps

1. [step_1.md](./step_1.md): new fragment text, test assertions, docs (one commit).
