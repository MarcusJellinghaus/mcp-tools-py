# Step 1: New `check_instructions` fragment (test first) + upgrade note

See [summary.md](./summary.md) for the goal and the rules.

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_1.md`. Implement
> step 1 only: first add the test `test_check_instructions_rules` to
> `TestPromptFragments` in `tests/test_toolkit.py` and run it to confirm it
> fails against the current fragment; then replace the `check_instructions`
> string in `PythonToolkit.prompt_fragments()` with the text given in this
> step; then add the upgrade-note entry. Do not change any other fragment,
> `llm_permissions` or `_EXPECTED_PERMISSIONS`. Run mypy, ruff and pytest on
> `tests/test_toolkit.py`, then the full unit suite once
> (`markers=["not integration"]`), format the code, and make one commit.

## WHERE

- `tests/test_toolkit.py`: class `TestPromptFragments`
- `src/mcp_tools_py/toolkit.py`: `PythonToolkit.prompt_fragments()`, the
  `"check_instructions"` entry (currently lines ~615-618)
- `docs/upgrade-notes.md`: top of the file, directly after the intro line
  and its `---`

## WHAT

### Test (write first, must fail before the fragment change)

```python
def test_check_instructions_rules(self) -> None:
    text = PythonToolkit().prompt_fragments()["check_instructions"].lower()

    for name in ("mypy", "ruff", "pytest"):
        assert name in text
    assert "run_pylint_check" in text
    assert "only when" in text
    for phrase in ("full depth", "deptry", "final gate"):
        assert phrase not in text
    assert "\n" not in text
```

Leave the existing `assert fragments["check_instructions"]` and
`test_describe…`'s `_EXPECTED_PERMISSIONS` check as they are.

### Fragment (replace the current two-line string)

```python
"check_instructions": (
    "After each change, run `run_mypy_check`, `run_ruff_check` and "
    "`run_pytest_check`. While working, test only the changed modules: "
    "pass their test files as relative paths in `extra_args` (an absolute "
    "path is ignored and the whole suite runs). Run the full unit suite "
    "once before you finish, as the project's rules define it; if it "
    "fails, fix and re-run only the failed tests and the changed modules' "
    "tests. Run `run_pylint_check` only when a check gate or CI reports a "
    "pylint finding, or when the issue or the user asks for it; a check "
    "list in a plan step or tracker sub-task does not count as asking."
),
```

### Upgrade note (insert as the first entry)

```markdown
## `check_instructions` no longer asks for pylint per change (#321)

The toolkit's `check_instructions` fragment now asks for mypy, ruff and pytest
after each change: the tests of the changed modules while working (relative
test-file paths in `extra_args`), the full unit suite once before finishing.
pylint runs only when a check gate or CI reports a pylint finding, or when the
issue or the user asks for it. The "at full depth, also run the other
checkers" sentence is gone; those checkers stay in `check@full`.
`check_instructions.unattended`, `fix.check`, `fix.test` and `llm_permissions`
are unchanged.

---
```

## HOW

- No new imports, functions or decorators. The fragment is one parenthesised
  string-literal concatenation: a single paragraph, no newlines.
- Keep the `prompt_fragments()` docstring unchanged (it describes the keys,
  not the text).

## ALGORITHM

None. Static string.

## DATA

`prompt_fragments()` still returns `dict[str, str]` with the same five keys;
only the value of `"check_instructions"` changes.

## Checks before commit

- `run_mypy_check`, `run_ruff_check`
- `run_pytest_check(markers=["not integration"], extra_args=["tests/test_toolkit.py"])`
- `run_pytest_check(markers=["not integration"])` once
- `run_format_code`, then `git_commit` with `paths` = the three files above

Commit message: `feat(toolkit): check_instructions drops per-change pylint (#321)`
