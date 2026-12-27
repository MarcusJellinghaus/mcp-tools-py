# The mcp-coder Process

[mcp-coder](https://github.com/MarcusJellinghaus/mcp_coder) turns GitHub issues into reviewed pull requests with LLM sessions. It is an example of [level 4](maturity-levels.md#level-4-llm-driven): you decide what to build and what to merge, and the steps between can run alone.

## From issue to pull request

| Step | Who | Role of the checks |
|---|---|---|
| 1. Discuss the issue | You and the LLM | – |
| 2. Create a plan | Automatic | – |
| 3. Review the plan | You and the LLM, or automatic | – |
| 4. Implement | Automatic | Local checks and CI, with automatic fixes: see [below](#how-the-checks-drive-the-implementation) |
| 5. Review the code | You and the LLM, or automatic | Pipeline results are part of the review |
| 6. Create the pull request | Automatic | CI runs all checks |
| 7. Merge | You, or automatic | CI must be green for the automatic merge |

If CI fails or there is a merge conflict on an open pull request, mcp-coder can start an LLM session to fix it. Starting these sessions automatically needs a Jenkins server. The automatic reviews and the automatic merge are off by default.

Details: [Development Process](https://github.com/MarcusJellinghaus/mcp_coder/blob/main/docs/processes-prompts/development-process.md).

## How the checks drive the implementation

This is the core of the process: checks find the problems, and the LLM fixes them, without you. There are three loops, from fast to thorough:

| Loop | Who starts the checks | Which checks | If something fails |
|---|---|---|---|
| **1. While coding** | The LLM, with the MCP tools | The checks your `CLAUDE.md` asks for, and the tests of the changed code | The LLM fixes it in the same session |
| **2. After each task, and after the last one** | mcp-coder | After each task: mypy and ruff. After the last task: also the unit tests | mcp-coder gives the findings to the LLM, then checks again. Up to 3 fix rounds |
| **3. After the push** | The CI pipeline | Everything in your pipeline, for example also pylint, import-linter, vulture and the file size limit | mcp-coder reads the CI log, the LLM finds the cause and fixes it, and mcp-coder pushes again. Up to 4 fix rounds |

**Why three loops?**

- **Loop 1** is the fastest: the LLM still knows what it just changed.
- **Loop 2** doesn't trust the LLM's word. mcp-coder runs the checks itself, so "all checks pass" is a result, not a claim.
- **Loop 3** runs the slow checks and those that rarely find something. They cost no time during the coding, but their findings still get fixed automatically.

**When the LLM can't fix it:** findings left after a single task don't stop the work, because a later task may solve them. Findings left after the last task, or in CI, stop the run. The issue then gets a "failed" label, and you take over.

**What your project needs for loop 3:** CI must run on every push to a branch, because there is no pull request yet at this point. If no pipeline runs, mcp-coder skips this loop. Checks that run only on pull requests come later. See [CI pipeline](ci-and-repo.md#ci-pipeline).

Details: [Implementation](https://github.com/MarcusJellinghaus/mcp_coder/blob/main/docs/processes-prompts/processes/05-implementation.md).

## How it uses mcp-tools-py

Install mcp-coder with its Python part: `pip install "mcp-coder[python]"`. Then connect the two in `pyproject.toml`:

```toml
[tool.mcp-coder.toolkit]
toolkit = "mcp-tools-py"

[tool.mcp-tools-py]
formatter = "ruff"
```

Your project must state its formatter, here or with a `[tool.ruff.format]` table. Otherwise mcp-coder stops before it starts the LLM.

mcp-coder then uses mcp-tools-py for the checks in loop 2 and formats the code before each commit. You can change which checks run at which step. See [Toolkits](https://github.com/MarcusJellinghaus/mcp_coder/blob/main/docs/configuration/toolkits.md#bindings).

## The parts of the setup

| Part | What it does |
|---|---|
| **Skills** (`.claude/skills/`) | Ready-made instructions for each step, such as `/issue_analyse`, `/plan_review` and `/implementation_review` |
| **Knowledge base** (`.claude/knowledge_base/`) | Rules for planning, refactoring and Python that the skills use |
| **`CLAUDE.md`** | The rules of your project: which tools to use and which checks must pass |
| **`.mcp.json`** | Starts the MCP servers: mcp-tools-py for the checks, mcp-workspace for files, Git and GitHub |
| **Status labels** | Show on GitHub at which step an issue is |

`mcp-coder init` installs the skills and the knowledge base. `mcp-coder verify` checks the whole setup.

Start here: [Repository Setup Guide](https://github.com/MarcusJellinghaus/mcp_coder/blob/main/docs/repository-setup/README.md).
