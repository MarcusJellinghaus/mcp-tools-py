# Step 3: rules text: pylint runs in CI only

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_3.md`) as one commit.
Documentation only; no source changes.

## WHERE

- `.claude/CLAUDE.md`: the **Pylint:** paragraph under "Code quality checks"
- `docs/architecture/architecture.md`: "CI Pipeline" section, `push-checks` and `pr-checks` bullets
- `CONTRIBUTING.md`: "Before Submitting", item 2
- `.claude/knowledge_base/python.md`: whole file

## WHAT

1. `.claude/CLAUDE.md`: replace the whole paragraph that starts with `**Pylint:** not run per change.` with this text, word for word:
   ```
   **Pylint:** runs in CI only, on every push — not per change, and not in the local check gates (`implement_final`, `mcp-coder rebase`). Run `mcp__mcp-tools-py__run_pylint_check` only when CI reports a pylint finding, or when the issue or the user asks for it. A check list in a plan step or tracker sub-task does not count as asking.
   ```
2. `docs/architecture/architecture.md`, CI Pipeline: change the two bullets to
   ```
   - **push-checks** (every push, not again on the PR): ruff-format, ruff, mypy, file-size, no-url-deps, import-linter, vulture, pylint (configured in `pyproject.toml`, incl. `R0401`; `--jobs 0`)
   - **pr-checks** (PR, main push, dispatch): tach, deptry
   ```
   Leave the Conventions line ("pylint runs at the toolkit's `check@full` and in CI") as it is; #335 already updated it.
3. `CONTRIBUTING.md`: replace
   ```
   2. **Run pylint** before opening a PR; CI runs it too:
   ```
   with
   ```
   2. **pylint** runs in CI on every push; to run it locally:
   ```
   Keep the `pylint ./src ./tests` code block below it. The "PR Review Process" list stays unchanged; it is still correct.
4. `.claude/knowledge_base/python.md`: overwrite it with mcp_coder's `main` copy, byte for byte. Use `copy_reference_files` (reference `mcp_coder`, source and destination `.claude/knowledge_base/python.md`, `overwrite=True`). If that tool is unavailable, use `read_reference_file` + `save_file`. Expect a diff beyond the pylint line (the conditional-import rule and the `PLC0415` bullet come with it); that is intended. If the file can't be read from mcp_coder, write one line to `pr_info/.blocked.txt` and stop.

## HOW

Text edits only. Don't copy bare mcp_coder issue numbers into these files; none of the texts above contain one.

## ALGORITHM

None.

## DATA

None.

## Tests

None; no test pins these texts.

## Done when

- CLAUDE.md, architecture.md and CONTRIBUTING.md say pylint runs in CI on every push and isn't part of the local gates.
- `python.md` is identical to mcp_coder `main`.
- The project's required checks pass.
