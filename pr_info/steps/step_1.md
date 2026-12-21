# Step 1 — Shared locator and test paths from pytest.toml / [tool.pytest]

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`) only.
Use TDD: write or adjust the tests listed below first, then the implementation. Move symbols with
the refactoring tool (`move_symbol`) rather than by hand. Finish with the project's checks passing
and one commit.

## WHERE

- New: `src/mcp_tools_py/utils/pytest_config_file.py`
- New: `tests/test_pytest_config_file.py`
- Modify: `src/mcp_tools_py/utils/project_config.py`
- Modify: `src/mcp_tools_py/code_checker_pytest/pytest_config.py` (only the import of the moved symbols, done by `move_symbol`)
- Modify: `src/mcp_tools_py/code_checker_pytest/runners.py` (docstring of `test_paths_note` only)
- Tests: `tests/test_resolve_test_paths.py`, `tests/test_project_config.py`,
  `tests/test_code_checker_pytest/test_test_paths_runner.py`, and any import of `DEDICATED_FILES`
  that `move_symbol` rewrites (e.g. `tests/test_code_checker_pytest/test_pytest_config.py`)

## WHAT

Move `DEDICATED_FILES`, `_FALLBACK_FILES` and `_fallback_file` from
`code_checker_pytest/pytest_config.py` into `utils/pytest_config_file.py`. `read_pytest_config` keeps
working on the moved names until step 2.

New in `utils/pytest_config_file.py`:

```python
TOML_CONFIG_FILES = ("pytest.toml", ".pytest.toml", "pyproject.toml")

@dataclass(frozen=True)
class PytestConfigFile:
    name: str | None          # file pytest reads; None when no file has pytest config
    table: dict[str, object]  # its pytest table; {} for an INI file or a problem
    ini_style: bool           # True only for [tool.pytest.ini_options]
    problem: str | None = None  # user-facing message: INI winner or both pyproject tables

def locate_pytest_config(
    root: Path, load_tool_tables: Callable[[], dict[str, object]]
) -> PytestConfigFile:
    """Raises ValueError for an invalid pytest.toml / .pytest.toml; OSError propagates.

    load_tool_tables returns pyproject.toml's [tool] tables. It is called only when
    no dedicated file exists, so an invalid pyproject.toml next to a winning
    dedicated file is never parsed (as in pytest). Its ValueError / OSError propagates."""
```

Messages (module constants or f-strings):
- INI winner: `f"pytest config is in {name}, which mcp-tools-py does not read; move it into pyproject.toml (recommended) or pytest.toml"`
- Both tables: `"pyproject.toml has both [tool.pytest] and [tool.pytest.ini_options], which pytest rejects; keep only one"`

Changed in `utils/project_config.py`:

```python
def _read_test_dirs(project_dir: str, toml_data: dict[str, object], warnings: list[str]) -> list[str]
```
`_read_test_dirs` = locate (loader `lambda: _tool_tables(toml_data)`) + `_test_dirs_from`, a new
helper with the value parsing only:
`def _test_dirs_from(config: PytestConfigFile, warnings: list[str]) -> list[str]`.
Its four remaining callers (`get_target_directories`, `get_test_directories`,
`resolve_target_directories`, `_resolve_source_dirs`) pass `project_dir`; they keep loading
pyproject.toml up front, as today.

`resolve_test_paths(project_dir, test_folder)` keeps its signature but no longer calls
`_load_pyproject` up front. It locates once with the same lazy loader as steps 2–3
(`lambda: read_pyproject_tool_tables(Path(project_dir))`) and calls `_test_dirs_from` on the
result. So a valid `pytest.toml` next to an invalid `pyproject.toml` gives that file's
`testpaths` instead of raising "Invalid pyproject.toml". With no `test_folder` and a
config problem, it returns `(["tests"], f"{problem}. Running 'tests'.")`.

New exceptions: `_read_test_dirs` can now raise `ValueError` (invalid `pytest.toml` /
`.pytest.toml`) and `OSError` (`_fallback_file` reading `tox.ini` / `setup.cfg`). Callers:
- `_resolve_source_dirs`: move the `_read_test_dirs` call into the existing `try` and catch
  `(ValueError, OSError)`, returning `f"Error resolving {label}: {exc}"`. So
  `resolve_source_directories` / `resolve_coverage_source` still return an error string, never raise.
- `resolve_target_directories`: widen `except ValueError` to `except (ValueError, OSError)` to keep
  "Never raises".
- `get_target_directories`, `get_test_directories`, `resolve_test_paths`: let both propagate and
  name `OSError` next to `ValueError` in their docstrings. Their callers already catch them
  (`server.py`, `toolkit_pytest.py`, `coverage_store.py`) or treat them as errors.

## HOW

- `pytest_config_file.py` imports only stdlib (`os`, `tomllib`, `dataclasses`, `pathlib`) and
  `mcp_tools_py.utils.file_utils.read_file` (already used by `_fallback_file`). It must **not**
  import `project_config` (that would be a circular import).
- `project_config.py` gains `import shlex` for the string `testpaths` split.
- `project_config.py` imports `locate_pytest_config` and `PytestConfigFile`. `_read_test_dirs`
  passes `lambda: _tool_tables(toml_data)` (its callers have already loaded pyproject.toml);
  `resolve_test_paths` passes `lambda: read_pyproject_tool_tables(root)` (same module).
- `pytest_config_file.py` imports `Callable` from `collections.abc`.
- `pytest_config.py` imports the moved names from `mcp_tools_py.utils.pytest_config_file`.

## ALGORITHM

`locate_pytest_config`:
```
for name in DEDICATED_FILES:
    if file exists: if name ends ".toml": data = tomllib parse (TOMLDecodeError -> ValueError(f"Invalid {name}: ..."));
                     return PytestConfigFile(name, data["pytest"] if dict else {}, False)
                    else: return PytestConfigFile(name, {}, False, ini_problem(name))
tool_tables = load_tool_tables()   # only now: no dedicated file exists
pytest = tool_tables["pytest"] if dict else {}; ini = pytest["ini_options"] if dict else None; native = pytest minus ini_options
if ini and native: return PytestConfigFile("pyproject.toml", {}, False, BOTH_TABLES)
if ini is not None or native: return PytestConfigFile("pyproject.toml", native or ini, not native)
fallback = _fallback_file(root); return PytestConfigFile(fallback, {}, False, ini_problem(fallback)) if fallback else PytestConfigFile(None, {}, False)
```

`_read_test_dirs`:
```
return _test_dirs_from(locate_pytest_config(Path(project_dir), lambda: _tool_tables(toml_data)), warnings)
```

`_test_dirs_from(config, warnings)`:
```
value = config.table.get("testpaths")
if config.ini_style and value is a str: value = shlex.split(value)  (ValueError from bad quoting -> value = None)
if config.ini_style and value is a list: return [str(v) for v in value]
if value is a list of str: return list(value)
warnings.append(config.problem or f"Warning: no usable testpaths in {config.name or 'the pytest config'}, defaulting to ['tests']"); return ["tests"]
```

`resolve_test_paths` (no `test_folder`):
```
root = Path(project_dir)
config = locate_pytest_config(root, lambda: read_pyproject_tool_tables(root))  # lazy, as in steps 2-3
if config.problem: return ["tests"], f"{config.problem}. Running 'tests'."
entries = _test_dirs_from(config, warnings)
... existing logic unchanged (warnings / empty -> ["tests"], glob expansion, "entries not found" note)
```
An invalid `pyproject.toml` still raises `ValueError` when no dedicated file wins (as today).

## DATA

- `PytestConfigFile` as above.
- `resolve_test_paths` → `(paths, note)`. The note is new for a config problem; the other notes
  are unchanged.
- `_read_test_dirs` → list of entries. Fallback warnings name the winning file or carry the problem.
- Where the wrong-type `testpaths` warning goes (Decision 4): into the `warnings` list, i.e.
  `TargetDirs.warnings` from `get_target_directories` and the `logger.warning` calls of
  `resolve_target_directories` / `_resolve_source_dirs`. `resolve_test_paths` keeps dropping
  `warnings` (as today for a non-list `testpaths`) and returns note `None`; only a config
  `problem` gets a run note.

## Tests (write first)

`tests/test_pytest_config_file.py` (`locate_pytest_config`):
- Precedence, parametrised: each pair of files from the order above → the earlier one wins.
- An empty `pytest.toml` wins over a `pyproject.toml` with `[tool.pytest.ini_options]`. `name="pytest.toml"`, `table={}`, `problem=None`.
- A `pytest.toml` without a `[pytest]` table → `table={}`. With `[pytest] testpaths = ["t"]` → the table is returned and `ini_style=False`.
- An invalid `pytest.toml` raises `ValueError` naming the file.
- `pytest.ini`, `.pytest.ini`, `tox.ini [pytest]`, `setup.cfg [tool:pytest]` → `problem` names the file and mentions `pyproject.toml` and `pytest.toml`.
- `tox.ini` / `setup.cfg` count only when pyproject has no pytest table; an empty `ini_options` counts as a table, an empty `[tool.pytest]` does not.
- Both tables non-empty → `problem` set, `name="pyproject.toml"`.
- No config anywhere → `PytestConfigFile(None, {}, False)`.
- A dedicated file exists → `load_tool_tables` is not called (pass a loader that raises
  `ValueError`; the dedicated file still wins).

`tests/test_resolve_test_paths.py`:
- `[tool.pytest.ini_options] testpaths = "checks"` → `["checks"]` (was `["tests"]`). `"a b"` → both entries.
- `[tool.pytest] testpaths = ["checks"]` → `["checks"]`; `[tool.pytest] testpaths = "checks"` →
  `(["tests"], None)` (no run note; the warning goes to `warnings`, see DATA).
- `pytest.toml` `[pytest] testpaths = ["checks"]` → `["checks"]`, even when pyproject.toml has a different `testpaths`.
- `pytest.ini` present (folder `tests` exists) → `["tests"]`, the note names `pytest.ini` and `pyproject.toml`.
- Explicit `test_folder` with `pytest.ini` present → `([folder], None)` (the explicit-path run
  note is added in step 4, in `check_code_with_pytest`).
- A valid `pytest.toml` with `[pytest] testpaths = ["checks"]` next to an invalid
  `pyproject.toml` → `(["checks"], None)`, no `ValueError`. An invalid `pyproject.toml` with no
  dedicated file still raises `ValueError`.

`tests/test_project_config.py`: `get_test_directories` / `get_target_directories` read
`[tool.pytest] testpaths` and `pytest.toml`. Adjust any assertion on the old warning text.
- `get_target_directories` with `[tool.pytest] testpaths = "checks"` → `TargetDirs.warnings`
  contains the "no usable testpaths in pyproject.toml" warning.
- Parametrised over an invalid `pytest.toml` and an unreadable `tox.ini` (patch
  `mcp_tools_py.utils.pytest_config_file.read_file` with `side_effect=OSError`):
  `resolve_source_directories(project, None)` and `resolve_coverage_source(project, None)` return
  a string starting `"Error resolving"`; `resolve_target_directories(project, None, "ruff")`
  returns a string starting `"Error resolving target directories"`. None of them raises.

`tests/test_code_checker_pytest/test_test_paths_runner.py`: `check_code_with_pytest` (with
`run_tests` patched as in the existing tests) on a project with `pytest.ini` → `test_paths_note`
names `pytest.ini`.

Also update docstrings in `project_config.py` that say `[tool.pytest.ini_options] testpaths` to
"the pytest config's `testpaths`" (`get_target_directories`, `get_test_directories`,
`resolve_test_paths`, `resolve_target_directories`) and the `test_paths_note` line in the
`check_code_with_pytest` docstring ("Note when `testpaths` is set but no entry exists, or when
the pytest config is not read, else None").
