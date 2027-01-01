# Step 1: import-linter `ignored_imports`

See [summary.md](./summary.md). `pyproject.toml` already requires
`import-linter>=2.18`.

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_1.md` and implement
> step 1 only. Keep the changes minimal. Run the project's checks and the tests
> named in the step. Do not edit `pr_info/TASK_TRACKER.md` beyond ticking your
> own tasks.

## Precondition

`pyproject.toml` lists `import-linter>=2.18` in `dependencies`, and the
lint-imports check, run after the rename, neither reports the contract
`mcp_coder_utils_isolation` as broken nor errors. Otherwise write one line to
`pr_info/.blocked.txt` and stop.

## WHERE / WHAT

1. `.importlinter`, contract `mcp_coder_utils_isolation`: rename
   `ignore_imports` to `ignored_imports`. Entries unchanged.
2. `docs/architecture/architecture.md`: rename both mentions of `ignore_imports`.
3. `tests/test_target_scripts_contract.py`, module docstring only: it calls
   naming an ancestor of the source module as forbidden "a silent no-op in
   import-linter". From 2.18 on, import-linter reports such a contract as broken.
   Say that, so the spelling is still not a usable contract.
4. `docs/upgrade-notes.md`: new entry at the top (newest first), same format as
   the others, `(#369)`:
   - import-linter minimum is now 2.18.
   - 2.18 checks overlapping packages in `forbidden` contracts more strictly, so
     a project's contracts may report new findings.

## HOW / ALGORITHM / DATA

Configuration and text only. No functions, no new data.

## TESTS

- No test changes beyond the docstring; the tests stay.
- Slow/integration: `tests/test_target_scripts_contract.py` (all tests marked
  `integration`).
