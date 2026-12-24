# Step 1 — Drop covered folders for mypy and bandit

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_1.md`) for issue #353. Write the tests first, see them
fail, then implement. Keep the change minimal: one private helper plus a few
lines in `resolve_target_directories`. One commit for the whole step.

## WHERE

- `src/mcp_tools_py/utils/project_config.py`
- `tests/test_script_directories.py`
- `tests/test_code_checker_mypy/test_integration.py`
- `docs/pyproject-configuration.md`
- `README.md`

## WHAT

New private helper next to `_path_key` / `_overlaps`:

```python
def _is_inside(inner: tuple[str, ...], outer: tuple[str, ...]) -> bool:
    """Whether path key *outer* equals or contains *inner*, as mypy sees it.

    Returns:
        True when *outer* is a prefix of, or equal to, *inner* and no part of
        *inner* below *outer* starts with ``.`` (mypy skips dot-folders when
        it walks *outer*, so such a folder is not covered).
    """
```

`resolve_target_directories(project_dir, target_directories, tool)` — signature
unchanged. After `dirs = existing + (scripts ...)`, before the `if dirs:`
return, reduce `dirs` when `tool in ("mypy", "bandit")`.

## HOW

- No new imports, no new constants, no change to callers
  (`toolkit_checks.py`, `checker_tools/*`, `formatter/*` stay as they are).
- The explicit-list early return and the `_read_script_dirs(...)` call against
  the full `existing` list stay exactly where they are.
- Update the `resolve_target_directories` docstring: for mypy and bandit a
  folder already covered by another one is dropped (covering one kept, first
  of equal ones, order kept; a dot-folder below the covering one is kept);
  why (mypy's "Duplicate module named", bandit's repeated findings); the
  other tools get the full list.

## ALGORITHM

```
if tool in ("mypy", "bandit"):
    keys = [_path_key(d) for d in dirs]
    dirs = [d for i, d in enumerate(dirs)
            if not any(j != i and _is_inside(keys[i], k)
                       and (k != keys[i] or j < i)
                       for j, k in enumerate(keys))]
```

`_is_inside`: `inner[:len(outer)] == outer and not any(p.startswith(".") for p in inner[len(outer):])`.

## DATA

`resolve_target_directories` still returns `list[str] | str`. Examples for
mypy and bandit:

| auto-detected list | result |
|---|---|
| `[".", "tests"]` | `["."]` |
| `["tests", "."]` | `["."]` |
| `[".", "."]` | `["."]` |
| `["src", "src/pkg/tests"]` | `["src"]` |
| `[".", ".tests"]` | `[".", ".tests"]` |
| `["src", "tests"]` | `["src", "tests"]` |

## TESTS

Write first, in `tests/test_script_directories.py` (reuse `_project`):

1. `test_covered_folder_is_dropped`, parametrized over tool in
   `("mypy", "bandit")` × the layouts in the DATA table except
   `["src", "tests"]`, built via `_project(where=..., testpaths=..., dirs=...)`.
   Assert the exact list, so order and spelling are pinned.
2. `test_other_tools_keep_overlapping_folders`, parametrized over
   `("formatter", "ruff", "pylint", "vulture")` with `where=["tests"]`,
   `testpaths=["."]`: result is `["tests", "."]`.
3. Extend `test_explicit_list_wins`: `resolve_target_directories(project_dir,
   [".", "tests"], "mypy") == [".", "tests"]`.

Existing tests that must keep passing unchanged:
`test_no_scripts_gives_source_and_tests` (`src` + `tests` for every tool) and
`test_flat_layout_covers_every_script_folder`.

Then in `tests/test_code_checker_mypy/test_integration.py` add
`test_flat_layout_reports_type_errors(tmp_path)`:

- files: `pyproject.toml` with `[tool.setuptools.packages.find] where = ["."]`
  and an empty `[tool.mypy]` (stops mypy picking up a parent config);
  `tests/test_a.py` with `x: int = "a"\n`.
- `dirs = resolve_target_directories(str(tmp_path), None, "mypy")`, assert
  `dirs == ["."]`.
- `run_mypy_check(project_dir=..., python_executable=sys.executable,
  target_directories=dirs)`: `return_code == 1`, `error is None`, a message
  with code `"assignment"`, and no message containing `"Duplicate module"`.

Slow / integration tests: none with the `integration` marker; the new test in
`tests/test_code_checker_mypy/test_integration.py` runs real mypy and is part
of the unit suite.

## DOCS

- `docs/pyproject-configuration.md`, section "Target directory
  auto-detection": one paragraph — for mypy and bandit a folder already covered
  by another is dropped (rules as in the docstring); the other tools get the
  full list; an explicit `target_directories` is used as given; flat layouts
  may want `[tool.mypy] exclude = ['^build/']` (mypy skips `.venv`, not
  `build/`).
- Same file, "Caveats → Duplicate module names" (script-directories section)
  and the `Duplicate module named ...` bullet under "Import resolution is
  yours too": one sentence each — overlapping target folders no longer cause
  it; same-named files in separate folders without `__init__.py` still do.
- `README.md`, "Target Directory Auto-Detection": one sentence — mypy and
  bandit drop folders already covered by another one (e.g. `tests` under `.`).
