# Summary — #344 test@unattended: external markers configurable per project

## Goal

A project can replace the list of pytest markers that the toolkit's
`test@unattended` excludes, by setting in its `pyproject.toml`:

```toml
[tool.mcp-coder.toolkit.mcp-tools-py]
external-markers = ["mssql_integration"]
```

- Unset → today's list (`UNATTENDED_EXCLUDED_MARKERS`, mcp_coder's markers). mcp_coder needs no setting.
- Set → overrides (does not extend) the default.
- `[]` → valid, excludes nothing (distinct from unset).
- Entries are bare marker names; the toolkit turns each into `"not <name>"`.

## Architectural / design changes

| Area | Change |
|---|---|
| Config source | `PythonToolkit` starts reading its own config section, `self.config` (the `[tool.mcp-coder.toolkit.mcp-tools-py]` table mcp-coder passes to the constructor via `load_toolkit` → `cls(config.section)`). The Toolkit contract in mcp-coder-utils is unchanged. Same pattern as mcp_coder's `CommandToolkit`. |
| One resolver | New `resolve_excluded_markers(config, default)` in `toolkit_pytest.py` computes the effective `"not X"` list, or an error message string. `run`, `verify` and `prompt_fragments` each call it once and pass the result into the existing helpers, which already take `excluded` as a parameter. |
| Validation | The value must be a list; every entry a `str` with `isidentifier()` true and not a Python keyword (rejects `""`, `"a or b"`, `"not x"`, `and`/`or`/`not`). Reason: entries are joined into a pytest `-m` expression. One error message naming the key. |
| `run` | Only `test@unattended` uses the key. An invalid value there → `ActionResult(status="error")` before any pytest run. Every other action/depth ignores the key. |
| `verify` | Invalid value → one `error` item named `external-markers` (for `action` `None` and `"test"`). `verify("test")` with the key **set** → one `warning` item named `external-markers` listing the listed names that the project does not register (typo guard). Unset key → no new items, so `PythonToolkit()` with no config stays clean. |
| `prompt_fragments` | `check_instructions.unattended` is built from the effective list by a new helper `unattended_instructions(excluded, extra_args)` in `toolkit_pytest.py` (moved out of `toolkit.py`, which is near its 750-line limit). Invalid value → `""`, never an exception. `[]` → its own sentence (no `markers` filter). The text never contains the word "external". |
| Unchanged | `UNATTENDED_EXCLUDED_MARKERS` stays in `toolkit.py` as the default (six test files import it). `test@quick` still excludes every registered `*integration` marker. Groups come only from registered `*integration` markers; listed names are pure `not` filters. |

## Files

Modified:

- `src/mcp_tools_py/toolkit_pytest.py` — add `resolve_excluded_markers`, `unattended_instructions`; update module docstring and the `diagnose_group` docstring.
- `src/mcp_tools_py/toolkit.py` — `run` / `_run_test` take the resolved list; `verify` / `_marker_group_items` report config errors and unregistered names; `prompt_fragments` uses the helper.
- `tests/test_toolkit_unattended.py` — resolver tests; `test@unattended` with override, `[]`, invalid value.
- `tests/test_toolkit.py` — `check_instructions.unattended` with override, `[]`, invalid value.
- `tests/test_toolkit_verify.py` — config error item, unregistered-name warning, no item without config.
- `docs/pyproject-configuration.md` — new section for `external-markers`.
- `docs/upgrade-notes.md` — new entry at the top.

Created: none (besides these plan files).

## Steps

1. Resolver + `test@unattended` uses it (`step_1.md`)
2. `check_instructions.unattended` uses it (`step_2.md`)
3. `verify` reports invalid values and unregistered names (`step_3.md`)
4. Docs (`step_4.md`)
