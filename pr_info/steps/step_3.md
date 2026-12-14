# Step 3 — `check_instructions` text, docs and upgrade note

See [summary.md](./summary.md) for the overall design. This step is one commit.
It builds on steps 1 and 2.

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md`.
> Update the `check_instructions` prompt fragment, `docs/architecture/architecture.md`,
> `docs/user-config.md` and add the #335 entry at the top of
> `docs/upgrade-notes.md`, exactly as described. Leave historical upgrade-note
> entries and `.claude/CLAUDE.md` unchanged. Run the project's checks; all must pass.

## WHERE

- `src/mcp_tools_py/toolkit.py` — `PythonToolkit.prompt_fragments()`
- `docs/architecture/architecture.md`
- `docs/user-config.md`
- `docs/upgrade-notes.md`

## Tests first

`tests/test_toolkit.py::TestPromptFragments::test_check_instructions_rules`
already asserts `"`run_pylint_check` only when"` and the absence of
"full depth", "deptry", "final gate"; it keeps passing. Add one assertion to
it: `assert "check gate" not in text`.

## WHAT / HOW

### `src/mcp_tools_py/toolkit.py`

In `check_instructions`, replace
`"Run `run_pylint_check` only when a check gate or CI reports a pylint finding"`
with
`"Run `run_pylint_check` only when CI reports a pylint finding"`.
Keep the rest of the string and its line wrapping style.

### `docs/architecture/architecture.md` (Conventions, "Quality Gates")

Replace
"pylint runs in the `implement_final` gate, in `mcp-coder rebase` and in CI"
with
"pylint runs at the toolkit's `check@full` and in CI".

### `docs/user-config.md` (`pylint_workers` section)

- "Defines pylint's `--jobs` for `run_pylint_check` and the toolkit's
  `check@*` actions." → "... and the toolkit's `check@full` action."
- Placement bullet: `check@*` → `check@full`, and replace "After a pylint
  error, which can end in multi-line stderr, the line follows on a line of
  its own." with "After a pylint error the line follows `\"; \"` instead of a
  space, so it never reads as part of the error text."
- Verify and timeouts: "(`check@*` already defaults to 600 s)" →
  "(`check@full` already defaults to 600 s)".

### `docs/upgrade-notes.md` — new entry directly under the `---` after the intro

```markdown
## Toolkit check depths: `quick` and `standard` run mypy + ruff (#335)

`check@quick` now runs mypy and ruff (was mypy); `check@standard` runs mypy
and ruff (was mypy and pylint). `check@full` is unchanged and is now the only
depth that runs pylint. With mcp-coder's default bindings the per-task check
(`implement_task`), the final gate (`implement_final`) and both rebase
bindings now fail on ruff findings, and the final gate and rebase no longer
fail on pylint findings — pylint runs in each repo's CI and at `check@full`.
`llm_permissions["check"]` follows the depths: `quick` and `standard` grant
`run_mypy_check` and `run_ruff_check`, so rebase sessions get
`run_ruff_check` instead of `run_pylint_check`.

The toolkit's ruff run never writes files (`--no-fix --no-fix-only`, even
with `[tool.ruff] fix = true`), and a ruff exit code 2 (e.g. a broken ruff
config) is an `error` with ruff's stderr, no longer "no issues".

A repo whose code is not ruff-clean under its own `[tool.ruff]` config fails
its gate after upgrading. ruff runs from mcp-tools-py's environment
(`ruff>=0.16.8`); keep the ruff version pinned in a repo's CI compatible, or
newly stable rules can make the gate and CI disagree.

---
```

## DATA

None — text only.

## Done when

- `check_instructions` no longer mentions a check gate reporting pylint.
- The three docs describe pylint at `check@full` and CI only; the new
  upgrade note is the first entry. Historical entries are unchanged.
- The project's checks pass.
