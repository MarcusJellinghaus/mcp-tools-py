# Step 4: docs

Read [summary.md](summary.md) first. Steps 1–3 are done.

## LLM prompt

> Implement step 4 of `pr_info/steps/summary.md` as described in
> `pr_info/steps/step_4.md`. Docs only; one commit for this step.

## WHERE

- `docs/pyproject-configuration.md` — section "Target directory
  auto-detection", after the paragraph "Only source and test directories that
  actually exist on disk are included…".
- `docs/upgrade-notes.md` — new entry at the top, below the intro `---`.
- `docs/architecture/architecture.md` — one bullet for
  `utils/python_layout.py` in the module list, next to `utils/project_config.py`.

## WHAT

1. `pyproject-configuration.md`, one short paragraph plus the example:
   - Python files outside the source, test and script folders are not
     checked; mypy sees them only when a checked file imports them.
   - The toolkit's `verify` (actions `None` and `check`) reports the covered
     folders and the Python files outside, found with git (tracked files plus
     untracked files not ignored; dotted folders and venvs skipped):

     ```
     src, tests; 5 Python files outside: tools/ (4), vulture_whitelist.py
     ```

   - `warning` when no configured source folder exists but Python files are
     outside; `error` when no folder resolves. Without git, only the folders.
   - Fix: name the folders in `where`, list them in `script-directories`, or
     move the code.
2. `upgrade-notes.md`: heading
   `## Toolkit verify: \`target directories\` item (#352)`; 3–4 bullets: new
   item for actions `None` and `check` (not `format`, `test`); statuses as
   above; check runs and MCP tools unchanged.
3. `architecture.md`: `utils/python_layout.py` — the Python files git lists
   (filtered) and the `target directories` verify report
   (`layout_verify`), returned as a tuple like `workers_verify`.

## HOW / ALGORITHM / DATA

none (docs only).

## TESTS

none. Slow or integration tests: none.
