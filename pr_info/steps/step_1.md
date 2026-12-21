# Step 1: New `check_instructions` text, test and docs

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_1.md`).
> Implement this step: first extend the test (TDD — it must fail), then replace
> the `check_instructions` text, then update the two docs. Run the project's
> checks; all must pass. Produce exactly one commit.

## WHERE

- `tests/test_toolkit.py`: `TestPromptFragments.test_check_instructions_rules`
- `src/mcp_tools_py/toolkit.py`: `PythonToolkit.prompt_fragments(self) -> dict[str, str]`,
  the `"check_instructions"` entry of the returned dict
- `docs/architecture/architecture.md`: Conventions › Quality Gates bullet
- `docs/upgrade-notes.md`: new entry at the top

## WHAT

No new functions, imports or signatures. `prompt_fragments` keeps its signature
and its keys. Only the value of `"check_instructions"` changes.

## HOW

### 1. Test first (`tests/test_toolkit.py`)

Keep every existing assertion in `test_check_instructions_rules`. These require
"mypy", "ruff", "pytest" and "`run_pylint_check` only when", and forbid
"full depth", "deptry", "final gate", "check gate" and "\n". Add, after the
existing assertions:

```python
assert "integration tests relevant" in text
assert "do not run other slow or integration tests" in text
```

`text` is already lowercased. Run the test: it must fail.

### 2. Fragment text (`src/mcp_tools_py/toolkit.py`)

Replace the `"check_instructions"` value with exactly this single line, no
newline. Write it as implicitly concatenated string pieces inside parentheses,
as today. Each piece except the last ends with a space so that words don't run
together.

```
After each change, run `run_mypy_check`, `run_ruff_check` and `run_pytest_check`. While working, run only the fast (unit) tests of the changed modules (relative paths in `extra_args`, with the project's fast-test filter; an absolute path runs the whole suite) and the slow or integration tests relevant to the change. Do not run other slow or integration tests; they run at a later stage. Before you finish, run the full fast (unit) suite once; if that fails, fix and re-run only the failed tests and the changed modules' tests. The project's rules define which tests are fast. Run `run_pylint_check` only when CI reports a pylint finding, or when the issue or the user asks for it; a check list in a plan step or tracker sub-task does not count as asking.
```

The test now passes.

### 3. Architecture doc (`docs/architecture/architecture.md`)

In the Quality Gates bullet, replace
`the full unit suite once before finishing` with
`the full fast (unit) suite once before finishing`. Leave the rest of the line
unchanged.

### 4. Upgrade notes (`docs/upgrade-notes.md`)

Insert directly after the `---` that follows the intro line, above
`## pytest config read from pytest.toml ... (#346)`, followed by a blank line
and `---`:

```markdown
## `check_instructions`: fast tests plus relevant integration tests while working (#323)

While working, the fragment now asks for the fast (unit) tests of the changed
modules, with the project's fast-test filter, plus the slow or integration tests
relevant to the change. It says not to run other slow or integration tests.
"The full unit suite" becomes "the full fast (unit) suite".
`check_instructions.unattended`, `fix.check` and `fix.test` are unchanged.
```

Do not edit older entries, such as #321.

## ALGORITHM

None. This step changes only a string literal.

## DATA

`PythonToolkit().prompt_fragments()` returns
`dict[str, str]` with the keys `language_context`, `check_instructions`,
`check_instructions.unattended`, `fix.check`, `fix.test` (unchanged).
`check_instructions` is the single-line string above.

## Commit

One commit containing the test, `toolkit.py` and both docs, for example:
`feat(toolkit): check_instructions runs only fast and relevant integration tests (#323)`
