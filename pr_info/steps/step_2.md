# Step 2 — Upgrade-notes entry

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_2.md`): add the upgrade-notes entry. One commit.

## WHERE

`docs/upgrade-notes.md` — new section at the top, directly after the
`Behaviour changes to check when upgrading. Newest first.` intro and its `---`,
followed by its own `---` separator, in the style of the existing entries.

## WHAT

Heading: `## pylint: "could not run" is an error, not "no issues" (#365)`

Content (short, plain):
- When pylint could not run — empty stdout (any exit code) or exit-code bit 32
  (usage error) — `run_pylint_check` replies `Pylint analysis failed: pylint
  could not run (exit N): <stderr or stdout, end kept>` instead of "No issues
  found". With no output at all, the text says an argument in `extra_args`
  probably redirected the output (e.g. `--output=FILE`).
- `check@full` changes from `ok` to `error` for repos whose pylint config is
  broken (e.g. `max-line-length = "abc"` or a raising `init-hook` in
  `[tool.pylint]`). Fix the config.
- Runs whose JSON holds findings, including fatal `F0001`/`F0002` and syntax
  errors (`E0001`), and clean runs with `--fail-under` are unchanged.

## HOW / ALGORITHM / DATA

None (documentation only).

## TESTS

None to write. Slow or integration tests exercising this step: none.
