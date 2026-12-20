# Step 4 — Docs

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_4.md`).
Steps 1–3 are done. Documentation only; no code or test changes. One commit.

## WHERE

- `docs/pyproject-configuration.md`
- `docs/upgrade-notes.md`

## WHAT / HOW

### `docs/pyproject-configuration.md`

- Intro paragraph: mention the toolkit's own section `[tool.mcp-coder.toolkit.mcp-tools-py]`.
- New section after the `script-directories` section, separated by `---`:
  `## [tool.mcp-coder.toolkit.mcp-tools-py] external-markers — test@unattended exclusions`.
  Content, short:
  - Example:
    ```toml
    [tool.mcp-coder.toolkit.mcp-tools-py]
    external-markers = ["mssql_integration"]
    ```
  - Read by the mcp-coder toolkit only (`test@unattended`, `verify("test")`,
    `check_instructions.unattended`); the MCP tools ignore it.
  - Unset → the built-in list (claude_cli, copilot_cli, langchain, llm, jenkins, install
    `_integration`). Set → replaces it, never extends. `[]` → excludes nothing.
  - Entries: bare marker names (`"mssql_integration"`, not `"not mssql_integration"`);
    each becomes a `not <name>` filter on every group.
  - Errors: not a list, a non-string, `""`, or anything other than a plain identifier
    (e.g. `"a or b"`) → `test@unattended` returns `error`, `verify` an `error` item,
    `check_instructions.unattended` is empty. Other actions ignore the key.
  - `verify("test")` warns about listed names the project does not register (a typo would
    otherwise bring the group back).
  - Groups come only from registered `*integration` markers; listed names are pure filters.
  - `test@quick` is unaffected: it excludes every registered `*integration` marker. A listed
    marker whose name does not end in `integration` (e.g. `performance`) still runs at `test@quick`.
  - Older mcp-tools-py versions ignore the key.

### `docs/upgrade-notes.md`

New entry at the top (newest first), same style as the others:
`## Toolkit test@unattended: excluded markers configurable per project (#344)` —
what the key does, that the default is unchanged (mcp_coder needs no setting), the new
`external-markers` verify item, and a link to the new section in
`pyproject-configuration.md`.

## DATA

None.

## Tests

None (docs only).
