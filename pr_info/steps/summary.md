# Summary: verify shows which folders the checks cover, and Python files outside them (#352)

## Goal

`PythonToolkit.verify` gets one new item, `target directories`, for actions
`None` and `"check"` only. It names the folders the checks cover and the
Python files outside them, which today are skipped silently while check runs
report `ok`.

| Situation | Status |
|---|---|
| Folders found | `ok`; message names the folders and any Python files outside |
| No configured source folder exists, but Python files exist outside | `warning`, hint naming `packages.find where` and `script-directories` |
| No folder can be resolved | `error` with the resolver's message |

Example message:

```
src, tests; 5 Python files outside: tools/ (4), vulture_whitelist.py
```

Check runs, check summaries, check status and the MCP tools stay unchanged.
`verify("format")` and `verify("test")` never get the item (mcp-coder's
`check_formatter_config` stops workflows on any `error` item of `format`).

## Architectural / design changes

- **New module `utils/python_layout.py`**, pure helper, no `mcp_coder_utils`
  import (so `.importlinter` needs no new exception):
  - `list_python_files(project_dir)` — runs
    `git ls-files -z --cached --others --exclude-standard -- "*.py"` through the
    `utils.subprocess_runner` shim and filters the output (dotted folders,
    folders containing `pyvenv.cfg`, deleted files). `None` when git is
    missing, the folder is not a repo, git fails or times out.
  - `layout_verify(project_dir)` — returns `(status, message, hint)`, the same
    tuple pattern as `utils/cpu_workers.workers_verify`. The folder list is
    ruff's: `resolve_target_directories(project_dir, None, "ruff")`, which
    includes `script-directories`.
- **`utils/project_config.py`** gains `_is_inside(key, folder_key)`: a one-way
  "is inside or equal" check on `_path_key` keys (`_overlaps` works both
  ways). #353 reuses it. Nothing else in the file changes.
- **`toolkit.py`**: `verify` appends
  `VerifyItem(LAYOUT_ITEM, *layout_verify(project_dir))` for `None` and
  `"check"`. `toolkit.py` builds the `VerifyItem`, as it does for
  `pylint_workers`.
- Design choices (KISS): no exclusion list (`setup.py`, `vulture_whitelist.py`
  are reported like any file); no caching; groups sorted alphabetically, capped
  at 5 with `, +K more`; fixed git timeout constant; `plural()` reused from
  `utils/report_counts.py`; no git → only the folders, never an error.

## Files

Created:

- `src/mcp_tools_py/utils/python_layout.py`
- `tests/test_python_layout.py`

Modified:

- `src/mcp_tools_py/utils/project_config.py` — `_is_inside`
- `src/mcp_tools_py/toolkit.py` — `verify` item and docstring
- `tests/test_toolkit_verify.py` — `test_healthy_environment_is_all_ok`,
  `test_check_reports_every_full_tool`, plus a test that `format` / `test`
  omit the item
- `docs/pyproject-configuration.md` — target directory auto-detection
- `docs/upgrade-notes.md` — new entry
- `docs/architecture/architecture.md` — one line for the new module

## Steps

1. `list_python_files`: git listing and filtering — [step_1.md](step_1.md)
2. `_is_inside` and `layout_verify`: status, message, hint — [step_2.md](step_2.md)
3. Wire the item into `PythonToolkit.verify` — [step_3.md](step_3.md)
4. Docs — [step_4.md](step_4.md)

## Out of scope

- Repos with empty check bindings don't see the item (`mcp-coder verify` asks
  only for actions a binding uses).
- The overlap reduction for mypy/bandit (#353).
