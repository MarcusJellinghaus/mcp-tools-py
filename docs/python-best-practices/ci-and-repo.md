# CI and Repository

## CI pipeline

The pipeline is the safety net: it runs every check, also those that nobody ran locally. An LLM can also fix what it finds: see [how the checks drive the implementation](mcp-coder-process.md#how-the-checks-drive-the-implementation).

The easiest way is to let your LLM adapt a working one:

- [`ci.yml` of this repository](../../.github/workflows/ci.yml): start here
- [`ci.yml` of mcp-coder](https://github.com/MarcusJellinghaus/mcp_coder/blob/main/.github/workflows/ci.yml): larger, with more checks

```text
Read this ci.yml: <link>. Explain which parts are useful for my project.
Then write a small pipeline with ruff, mypy and pytest, and keep these rules:
- run on every push, on every branch
- one job per check, with fail-fast: false
- read-only permissions, and actions pinned to a commit
- take all tool settings from pyproject.toml
- report the coverage of the changed lines with diff-cover, but never fail on it
```

**Why these rules?**

- **Every push:** the LLM gets feedback before there is a pull request. When the pipeline gets slow, move the checks that rarely find something, such as tach and deptry, to pull requests only.
- **One job per check, no fail-fast:** the LLM sees all problems at once and can fix them in one round.
- **Read-only, pinned actions:** a malicious dependency can't change your repository, and nobody can replace the code of an action.
- **Settings in `pyproject.toml`:** otherwise CI reports things the LLM can't see locally.

**Careful with job names:** if a branch rule requires a check, GitHub looks for its exact job name. After renaming a job, update the rule too, or every pull request waits forever.

## File size limit

An LLM works best when it can read a file whole. Large files fill the context window, and the LLM may miss important parts. This repository allows 750 lines per file.

| Where | How |
|---|---|
| In a session | `check_file_size`, from the MCP server [mcp-workspace](https://github.com/MarcusJellinghaus/mcp-workspace) |
| In CI | `mcp-coder check file-size --max-lines 750 --allowlist-file .large-files-allowlist` |

**Use the same limit in both places:** start mcp-workspace with `--file-size-limit 750`. Its default is 600.

The allowlist holds the files that are already too large. New files must stay below the limit, and the list should only get shorter. This command updates it: `mcp-coder check file-size --update-allowlist --max-lines 750`. It also adds new files that are too large, so look at the change before you commit it.

Split a file by topic, not just to get below the limit. `move_symbol` moves functions and updates the imports.

## Keep temporary files out

LLMs create plans, notes and small test scripts. Give them one folder, such as `.scratch/`, add it to `.gitignore`, and let CI fail if it appears in a pull request.

## Dependencies

[`dependabot.yml`](../../.github/dependabot.yml) in this repository uses these settings:

| Setting | Why |
|---|---|
| `cooldown: default-days: 7` | Waits a week before suggesting a new version. Broken or malicious releases are often found in that time |
| `versioning-strategy: increase-if-necessary` | Changes a requirement only if the new version doesn't fit. Good for libraries, because users keep more choice |
| `package-ecosystem: github-actions` | Updates the pinned actions too |

For your own version limits: raise a minimum only for a feature you use or a security fix, and write the reason next to it.

## GitHub security settings

They are in the repository settings and need no code:

| Setting | What it does |
|---|---|
| Dependabot alerts and security updates | Warns about known security problems and suggests the fix |
| Secret scanning with push protection | Stops a push that contains a password or token |
| CodeQL, default setup | Searches your code for security problems |
| Branch rules for `main` | Changes need a pull request and passing checks |

For private repositories, some of them need a paid plan.

Also useful:

- **`SECURITY.md`:** tells people how to report a problem.
- **[OpenSSF Scorecard](https://scorecard.dev/):** rates the security setup of a public repository. See [`scorecard.yml`](../../.github/workflows/scorecard.yml).

**Working with LLMs:** text from strangers, such as an issue in a public repository, can contain instructions for your LLM. Don't let an LLM act on it before a person you trust has read it.
