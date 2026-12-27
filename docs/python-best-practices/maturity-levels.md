# Maturity Levels

Find your level, then add the next one. You don't need every tool of a level before you start the next. The links lead to the explanation and the settings of each tool.

## Level 1: Basics

**Normal for every project, also a small one.**

| Add | Why |
|---|---|
| Git | Every change can be reviewed and undone. This matters even more when an LLM edits many files |
| [pytest](tools.md#pytest) | The only check that shows whether the code does the right thing |
| [ruff format](tools.md#ruff) | One layout, no discussions, small diffs |
| [ruff](tools.md#ruff) | Finds common mistakes in seconds |

**Ask the LLM:**

> Set up pytest and ruff in `pyproject.toml`. Format the code in its own commit. Then write tests for the most important functions. Don't change any behaviour.

## Level 2: Solid team project

**Normal when several people work on the code, or when others depend on it.**

| Add | Why |
|---|---|
| [CI pipeline](ci-and-repo.md#ci-pipeline) | The checks run on every change, and nobody can forget them |
| [Branch rule for `main`](ci-and-repo.md#github-security-settings) | GitHub allows a merge only if the checks pass. Without it, CI only warns |
| [mypy](tools.md#mypy) | Finds wrong calls and missing `None` checks without running the code |
| [Coverage report](tools.md#coverage) | Shows which code no test reaches |
| [Dependabot](ci-and-repo.md#dependencies) | Suggests updates, also for security problems |

**Ask the LLM:**

> Create a GitHub Actions workflow that runs ruff, mypy and pytest as separate jobs. Then add type hints until mypy passes.

## Level 3: Ready for LLMs

**Here the reason changes: these checks tell the LLM what it can't see.**

| Add | Why it helps an LLM |
|---|---|
| [mypy strict](tools.md#mypy) | Every function has types, so the LLM knows how to call it without reading its body |
| [More ruff rules](tools.md#ruff) | More mistakes are found before the review |
| [pylint](tools.md#pylint) | Finds some errors that ruff misses, and import cycles |
| [import-linter](tools.md#import-linter), [tach](tools.md#tach) | A forbidden import fails, even if it looks harmless and the tests pass |
| [vulture](tools.md#vulture) | Unused code misleads the LLM and fills its context |
| [deptry](tools.md#deptry) | An LLM easily imports a package that is not declared as a dependency |
| [File size limit](ci-and-repo.md#file-size-limit) | The LLM can read a file whole |
| [Checks as MCP tools](tools.md#mcp-tools-py) | The LLM runs the checks itself and gets short, clear results |
| `CLAUDE.md` | Tells the LLM which checks to run, and when |

A minimal `CLAUDE.md`:

```markdown
After each code change, run:
- run_ruff_check
- run_mypy_check
- run_pytest_check for the tests of the changed modules

All checks must pass. Before you finish, run all unit tests once.
Before each commit, run run_format_code.
Never silence a finding without giving the reason in a comment.
```

**Ask the LLM:**

> Read the code and describe its layers. Suggest import-linter contracts for them. Show me the violations before you change any code.

Decide the architecture yourself: the LLM can describe what is there, but not what you want.

### Climb in small steps

An existing project can have hundreds of findings. Don't fix them all at once:

1. Turn on **one** tool or rule group.
2. Freeze the old findings, so that only new code has to comply:

   | Tool | How to freeze |
   |---|---|
   | ruff | `ruff check --add-noqa="old finding"` writes the reason next to each one |
   | mypy | `ignore_errors = true` for the old modules |
   | File size | an allowlist of the files that are too large |
   | vulture | a whitelist file |

3. Let the LLM remove the frozen findings, module by module. Freezing is only for the start: new code gets fixed, not frozen.

## Level 4: LLM-driven

**The LLM works alone between your decisions.** You decide what to build and what to merge.

| Add | Why |
|---|---|
| Automatic implementation | The LLM works through a plan. The checks run after each task, so mistakes don't pile up |
| Automated reviews | A second LLM session reviews the plan or the code, and asks you when it is unsure |
| Automatic CI fixes | The LLM gets the findings of the pipeline and fixes them. You step in only when it can't |

In our experience, this level needs level 3 first. Without strong checks, an LLM working alone can produce mistakes faster than you find them.

[The mcp-coder process](mcp-coder-process.md) is one way to set it up. It shows [how local checks and CI work together](mcp-coder-process.md#how-the-checks-drive-the-implementation).

## Signals, not gates

Some numbers are useful to look at, but should not fail the CI:

- **Coverage:** a fixed target invites tests that run code without checking anything. Look at the gaps instead, above all in new code.
- **Complexity:** a very complex function is often a sign that the design needs a review. A hard limit invites the LLM to cut the function into pieces, which hides the problem. If you prefer a strict limit, mcp-coder uses one: ruff `C901` with a maximum of 15.

## More ideas

- Find duplicated code, for example with pylint `duplicate-code` or jscpd.
- Report `noqa` comments that are no longer needed (ruff `RUF100`).
- Flag `except Exception` that catches too much (ruff `BLE001`).
- Use stricter rules for tests (ruff `PT`).
- Add an architecture rule whenever a review finds a bad import.
