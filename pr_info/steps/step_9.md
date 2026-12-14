# Step 9 — Docs and upgrade note

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_9.md`.
> Steps 1–8 are done. Documentation only; describe behaviour, not history.
> One commit.

## WHERE

- `docs/upgrade-notes.md`
- `docs/pyproject-configuration.md` (section "`[tool.mcp-tools-py]` — subprocess timeouts")

## WHAT

1. `docs/upgrade-notes.md`: new section at the top (newest first), followed by `---`:

   `## Toolkit error summaries name the tool and the timeout setting (#330)`

   Content (short, one paragraph plus an example):
   - every `check@*` / `test@*` error summary, and every `test@*` skipped
     summary, is one line and names its tool; details (mypy's cache/command
     lines, pytest's `Command:` line and output snippets, problem lists) move
     to `raw`;
   - a timeout reads `<tool> timed out after N s (<source>)`, naming the
     `[tool.mcp-tools-py]` key that set it and the default, e.g. the target text;
   - `test@*` error/skipped summaries put the headline first and the notes
     (workers, test paths, unattended group lines) after it, joined by `"; "`;
     at `test@unattended` the failing group's line is replaced by
     `pytest (group <name>) …` — this supersedes #315's "one line per group"
     for error and skipped runs;
   - MCP-tool advice (`Retry with a larger timeout_seconds`, `-k in extra_args`,
     `-n 0`, `Pass … explicitly.`) no longer appears in toolkit summaries;
   - direct MCP tools are unchanged.
2. `docs/pyproject-configuration.md`: one paragraph after the precedence
   block: in toolkit summaries a timeout names the key that won (or the
   default: `check default 600 s` for mypy/pylint, `default 120 s` for the
   other check tools, `test default 1800 s` / `pytest default 300 s` for
   pytest), so the reader knows which key to raise.

## HOW / ALGORITHM / DATA

N/A — Markdown only. Keep wording consistent with `pr_info/steps/summary.md`
"Wording rules".

## Tests

None. Run the full unit suite once (project rules) before committing.
