# Summary — #353: mypy fails with "Duplicate module" when target folders overlap

## Problem

With auto-detection, `resolve_target_directories` returns source + test folders
concatenated. When one folder covers another (`where = ["."]` plus `tests`,
`testpaths = ["."]` twice, or `src` plus `src/pkg/tests`), mypy sees the same
files twice and stops with `Duplicate module named ...` (exit code 2), hiding
the real type errors. bandit reports the findings in the covered folder twice.

## Design change

One change, at the end of `resolve_target_directories`
(`src/mcp_tools_py/utils/project_config.py`):

- For `tool in ("mypy", "bandit")` only, drop every folder that another folder
  in the list already covers.
- The reduction runs **after** `script-directories` is validated against the
  full source/test list, so `where = ["."]` plus `script-directories` stays an
  error.
- An explicit `target_directories` is still returned as given (early return,
  untouched).
- `get_target_directories` is unchanged.
- formatter, ruff, pylint and vulture keep the full list (pylint can skip
  `tests/` when given `.` alone; the others handle overlaps).

Rules for "covered":

- Keep the covering folder; of equal folders keep the first.
- Order and original spelling are preserved: `["tests", "."]` → `["."]`.
- Paths are compared with the existing `_path_key` (case/separator-insensitive
  where the OS is).
- New one-way check `_is_inside(inner, outer)` (the existing `_overlaps` is
  symmetric). A nested folder is not covered when a part below the covering
  folder starts with `.` (`.` does not cover `.tests`): mypy's recursive
  discovery skips dot-folders, so dropping it would lose files.
- No exclusions are added. Flat layouts may need
  `[tool.mypy] exclude = ['^build/']`; that is documented, not automated.

No new modules, no new public API, no new constants.

## Files

Modified:

- `src/mcp_tools_py/utils/project_config.py` — new private `_is_inside`; the
  reduction inside `resolve_target_directories`; docstring.
- `tests/test_script_directories.py` — overlap cases for mypy/bandit, full list
  for the other tools, explicit list unchanged.
- `tests/test_code_checker_mypy/test_integration.py` — one real mypy run on a
  flat layout.
- `docs/pyproject-configuration.md` — target directory auto-detection, the two
  duplicate-module-name passages.
- `README.md` — target directory auto-detection section.

Created: none (besides these plan files).

## Out of scope

- `check@full` with `where = ["."]` still fails: deptry and coverage use
  `_resolve_source_dirs`.
- Same-named test files in folders without `__init__.py` still clash; that
  stays the project's `[tool.mypy]` setting (#308).

## Steps

1. [step_1.md](./step_1.md) — reduce covered folders for mypy and bandit, with
   tests and docs.
