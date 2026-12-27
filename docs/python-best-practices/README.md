# Python Best Practices for Development with LLMs

Which automated checks to use in a Python project, why, and when to run them. Written for Python developers who work with an LLM such as Claude Code.

These pages describe what worked for us in several projects, and what didn't. Take what fits your project.

## Why checks?

Tests, linters and type checkers find mistakes early, while they are still cheap to fix. Each one finds a different kind of mistake:

- **Tests:** the code does the wrong thing.
- **Type checker:** the parts don't fit together.
- **Linter:** the code contains a known bad pattern.
- **Architecture rules:** the code is in the wrong place.

## Why automated?

A check that someone has to remember gets forgotten. A CI pipeline runs the same checks on every change, for everyone, in a clean environment.

## Why do LLMs benefit even more?

An LLM writes code quickly, but it sees only part of the project.

- **Feedback:** an LLM can fix its own mistakes when a check tells it what is wrong.
- **Big picture:** architecture rules force it to respect a structure it can't see from a single file.
- **Context window:** small files can be read whole, and no dead code wastes space.
- **Cost:** a tool finds a problem at almost no cost. The LLM fixes it before a human, or a second LLM, spends time on a review. The review can then focus on the design.

## The four maturity levels

| Level | What you have | Main benefit |
|---|---|---|
| **1. Basics** | Git, pytest, formatter, ruff | Normal for every project |
| **2. Solid team project** | CI, branch rule for `main`, mypy, coverage report, Dependabot | Nothing gets merged unchecked |
| **3. Ready for LLMs** | Strict types and linting, architecture rules, dead code and dependency checks, file size limit, checks as MCP tools | The LLM gets precise feedback and stays inside your design |
| **4. LLM-driven** | Automatic implementation and automated reviews | The LLM works alone between your decisions |

Levels 1 and 2 are good practice with or without an LLM. From level 3 on, the main reason is the LLM.

**LLMs also help you climb.** Adding a strict type checker to an old project used to mean days of boring fixes. An LLM can set up the tool and fix the findings, while the tests show that nothing broke.

## Pages

- **[Maturity levels](maturity-levels.md):** what to add at each level, why, and how an LLM can help
- **[Tools](tools.md):** what each tool does, when to run it, which settings matter, and why
- **[Test markers](test-markers.md):** run fast tests now and slow tests later, and the mistakes to avoid
- **[CI and repository](ci-and-repo.md):** pipeline, file size limit, security settings
- **[The mcp-coder process](mcp-coder-process.md):** a full setup for level 4

This repository uses these practices itself. Its [`pyproject.toml`](../../pyproject.toml) and [`ci.yml`](../../.github/workflows/ci.yml) are working examples.
