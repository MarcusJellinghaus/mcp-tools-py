# Planning Principles

## Step Design

- **Merge tiny or intertwined steps.** Steps that are trivially small or tightly coupled should be combined. However, prefer several small steps over fewer large ones — small steps fit better in LLM context windows.
- **Split large steps.** Ideally each step can be completed such that the project's checks and tests still pass afterward.
- **One step = one commit.** Each step should produce exactly one commit, which the workflow makes after the step: write tests, implement, verify checks pass. If a step needs multiple fix-and-commit cycles, split it into smaller steps.
- **No separate "fix all issues" steps.** Quality checks passing is an exit criterion for each step, not a separate step.
- **No "verify everything" cleanup steps.** If each step leaves checks green, a final verification step is unnecessary. If you find yourself planning one, the earlier steps are too large.
- **Every step must have tangible results.** No preparation steps like "read docs" or "explore codebase" — analysis happens as part of implementation.
- **No need to fill in task tracker during planning.** This is done automatically as step 0 of implementation.
- **No rollback options needed.** Don't plan for how to undo steps.

## What a step may do

A step is run by the automated `implement` workflow. It asks only for what that run can do.

### A step must not ask for

- **Commits, pushes, branches, PRs, or waiting for / reading CI results.** The workflow commits and pushes after each step. `implement` itself waits for CI after the last task and tries to fix failures; `create-pr` waits again. So a step simply drops such a check.
- **Dependency changes** (adding, removing or upgrading a dependency) **and lockfile edits.** Other edits to the dependency manifest (tool config, test markers, metadata) are allowed unless they take effect only after a reinstall.
- **Shell commands:** no installs, ad-hoc scripts, or git through a shell.
- **GitHub writes** (comments, labels, PR edits). Headless runs allow only GitHub read tools.
- **Edits to protected files** (`.mcp*.json`, `.claude/settings*.json`, `.mcp-file-access`). They are read-only for the MCP file tools.
- **Work that needs a person** (manual tests, approvals, decisions).
- **Build or install state.** No exit criteria or tests that depend on anything that exists only after a build or install: installed package metadata such as entry points, console scripts, wheel/sdist contents, lockfile resolution. This includes "reinstall and verify" instructions. A step's exit criteria depend only on source and the project's checks and tests.

### A step may

- Read the code, the issue and the plan.
- Create, edit, move and delete repo files with the MCP file and refactoring tools, tests first.
- Run the project's configured checks, the formatter and the step's TESTS, and fix what they report.
- Tick its own tasks in `TASK_TRACKER.md`.
- Write `pr_info/.commit_message.txt`, and `pr_info/.blocked.txt` when a precondition fails.

### Where the other work goes

- **Dependency changes:** the planner edits the dependency manifest in the plan commit only when the issue asks for that dependency and no tracked lockfile must change. Otherwise it lists the change as an open item for the owner, and plan review reports it as a `high` finding that needs a human.
- **Work that needs a person:** listed in `summary.md` under "Open items for the owner", unless the issue already has it. Plan review shows these items to the user.

## Testing

- **No manual tests.** All tests must be automated.
- **Test structure mirrors source structure.** One test file per module, at the matching path under the test folder.
- **Parameterized tests** are a good idea to reduce the number of required test functions while covering more cases.

## Code Quality

- **If uncertain about the codebase, analyze it.** Don't guess — read the code and understand before planning changes.
- **If a question implies worsening code quality**, include small refactorings in the plan to actually improve it.

## Documentation

- **Docstrings** should document functions well, without examples.
- **CLI commands** should be documented via CLI help text and in the `docs/` folder.
