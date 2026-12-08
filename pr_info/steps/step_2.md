# Step 2: This repo's check-workflow docs (CLAUDE.md, CONTRIBUTING.md, architecture.md)

See [summary.md](./summary.md) for the goal and the rules. Step 1 must be done
(the toolkit fragment already states the new rules).

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_2.md`. Implement
> step 2 only: apply the three documentation edits below exactly, as in-place
> edits (no restructuring, no other sections touched). Docs only: no code or
> test change. Run `run_ruff_check` and the full unit suite once
> (`markers=["not integration"]`) to confirm nothing broke, format the code,
> and make one commit.

## WHERE

- `.claude/CLAUDE.md`: section `## Code quality checks`
- `CONTRIBUTING.md`: "Quality Assurance Process" and "Before Submitting"
- `docs/architecture/architecture.md`: "Conventions", the
  `- **Quality Gates**: …` line (~line 58)

If any of the "old" texts below is not found verbatim, write one line to
`pr_info/.blocked.txt` naming the file and the missing text, and stop.

## WHAT

### 1. `.claude/CLAUDE.md`, "Code quality checks"

a) Per-change list. Old:

````
```
mcp__mcp-tools-py__run_pylint_check
mcp__mcp-tools-py__run_pytest_check
mcp__mcp-tools-py__run_mypy_check
```
````

New:

````
```
mcp__mcp-tools-py__run_mypy_check
mcp__mcp-tools-py__run_ruff_check
mcp__mcp-tools-py__run_pytest_check
```
````

b) Directly after `All checks must pass before proceeding.`, insert two
paragraphs (the pylint one is mcp_coder's merged wording, verbatim):

```markdown
**Pytest:** while working, run only the tests of the modules you changed, as relative test-file paths in `extra_args` (an absolute path is ignored and the whole suite runs). Run the full unit suite once before you finish. If that run fails, fix and re-run only the failed tests and the changed modules' tests, not the full suite again.

**Pylint:** not run per change. It runs in the `implement_final` gate, in `mcp-coder rebase` and in CI. Run `mcp__mcp-tools-py__run_pylint_check` only when one of these reports a pylint finding, or when the issue or the user asks for it. A check list in a plan step or tracker sub-task does not count as asking.
```

Keep the `**Ruff:** …` line that follows unchanged.

c) Recipes. Old:

```python
# Fast unit tests (recommended for regular development)
mcp__mcp-tools-py__run_pytest_check(markers=["not integration"])
```

New:

```python
# Targeted: tests of the changed modules (relative paths)
mcp__mcp-tools-py__run_pytest_check(markers=["not integration"], extra_args=["tests/test_toolkit.py"])

# Full unit suite (once, before you finish)
mcp__mcp-tools-py__run_pytest_check(markers=["not integration"])
```

Leave "All tests (slow)", "Integration tests only", the marker lines and the
debugging hint unchanged.

### 2. `CONTRIBUTING.md`

a) "Quality Assurance Process": reword the intro and replace step 1
(pylint) with ruff; keep steps 2 and 3.

Intro. Old:
`After completing changes, **always** run the complete quality check pipeline:`
New:
`After each change, run:`

Step 1. Old:

````
1. **Run pylint checks:**
   ```bash
   pylint ./src ./tests
   ```
````

New:

````
1. **Run ruff checks:**
   ```bash
   ruff check src tests tools
   ```
````

b) Old: `From Claude Code, use the MCP tools instead: `run_pylint_check`, `run_pytest_check`, `run_mypy_check`.`
New: `From Claude Code, use the MCP tools instead: `run_ruff_check`, `run_pytest_check`, `run_mypy_check`.`

c) "Before Submitting": insert a new item 2 and renumber "Format the code"
to 3:

````
2. **Run pylint** before opening a PR; CI runs it too:
   ```bash
   pylint ./src ./tests
   ```
````

### 3. `docs/architecture/architecture.md`

Old:
`- **Quality Gates**: All three checks (pylint, pytest, mypy) must pass before proceeding`

New:
`- **Quality Gates**: mypy, ruff and pytest must pass after every change, run through the MCP tools (the changed modules' tests while working, the full unit suite once before finishing). pylint runs in the `implement_final` gate, in `mcp-coder rebase` and in CI`

## HOW

Text edits with `edit_file`; no imports, no code.

## ALGORITHM

None.

## DATA

None.

## Checks before commit

- `run_ruff_check`
- `run_pytest_check(markers=["not integration"])` once
- `run_format_code`, then `git_commit` with `paths` = the three files above

Commit message: `docs: per-change checks are mypy, ruff and pytest; pylint at the gate (#321)`
