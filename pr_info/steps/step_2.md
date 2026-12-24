# Step 2: `_is_inside` and `layout_verify` — status, message, hint

Read [summary.md](summary.md) first. Step 1 (`list_python_files`) is done.

## LLM prompt

> Implement step 2 of `pr_info/steps/summary.md` as described in
> `pr_info/steps/step_2.md`. Write the tests first, then the code. Keep it
> minimal; one commit for this step.

## WHERE

- `src/mcp_tools_py/utils/project_config.py` — add `_is_inside` next to
  `_overlaps`. If the file already has a one-way "is inside" helper on
  `_path_key` keys (from #353), use that one instead and add nothing.
  Do not change `_read_script_dirs` or any other function.
- `src/mcp_tools_py/utils/python_layout.py` — add `layout_verify` and constants.
- `tests/test_python_layout.py` — add tests.
- `tests/test_project_config.py` — add the `_is_inside` test.

## WHAT

```python
# project_config.py
def _is_inside(key: tuple[str, ...], folder_key: tuple[str, ...]) -> bool:
    """One-way check on two path keys from :func:`_path_key`.

    Returns:
        True when *key* equals *folder_key* or lies inside it; ``()`` (``.``)
        contains every key.
    """
    return key[: len(folder_key)] == folder_key
```

```python
# python_layout.py
LAYOUT_ITEM = "target directories"
_MAX_GROUPS = 5
_HINT = (
    "Name the source folders in [tool.setuptools.packages.find] where, "
    "or list other code folders in [tool.mcp-tools-py] script-directories."
)

def layout_verify(
    project_dir: Path,
) -> tuple[Literal["ok", "warning", "error"], str, str | None]:
    """Report the folders the checks cover and the Python files outside them."""
```

## HOW

- Imports in `python_layout.py`:
  `from mcp_tools_py.utils.project_config import _is_inside, _load_pyproject, _path_key, _read_source_dirs, resolve_target_directories`
  and `from mcp_tools_py.utils.report_counts import plural`.
- Folder list is ruff's: `resolve_target_directories(str(project_dir), None, "ruff")`.

## ALGORITHM

```
dirs = resolve_target_directories(str(project_dir), None, "ruff")
if isinstance(dirs, str): return "error", dirs, None
files = list_python_files(project_dir) or []
keys = [_path_key(d) for d in dirs]
outside = [f for f in files if not any(_is_inside(_path_key(f), k) for k in keys)]
message = ", ".join(dirs) + (f"; {_outside_text(outside)}" if outside else "")
sources = [s for s in _read_source_dirs(_load_pyproject(str(project_dir)), [])
           if (project_dir / s).is_dir()]
return ("warning", message, _HINT) if outside and not sources else ("ok", message, None)
```

`_outside_text(paths)`: group by first path part — a folder gives
`"<folder>/ (<count>)"`, a root file its name; groups sorted alphabetically;
first `_MAX_GROUPS` shown, then `", +K more"` with K the number of groups not
shown; prefixed with `f"{plural(len(paths), 'Python file')} outside: "`.

## DATA

- `("ok", "src, tests", None)`
- `("ok", "src, tests; 5 Python files outside: tools/ (4), vulture_whitelist.py", None)`
- `("warning", "tests; 1 Python file outside: server.py", _HINT)`
- `("error", "Error resolving target directories: No target directories found: ['src', 'tests']", None)`

## TESTS

`tests/test_project_config.py`:

- `test_is_inside`, parametrized over `(key, folder_key, expected)` built with
  `_path_key`: equal keys (`src`, `src`) → True; nested (`src/pkg/a.py`,
  `src`) → True; same-prefix sibling (`srcx`, `src`) → False; `()` (`.`)
  contains every key (`tools/a.py`, `.`) → True; reverse direction (`src`,
  `src/pkg`) → False. If #353's helper is reused and already has this test,
  add nothing.

Add to `tests/test_python_layout.py` (real git in `tmp_path`, as in step 1;
each test writes its own `pyproject.toml`). Tests that need a real `git`
binary are marked
`pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")`,
as in step 1:

- `test_root_file_without_source_folder_is_warning` (the reproduction): no
  `[tool.setuptools.packages.find]`, root `server.py` with `x: int = 'a'`,
  `tests/ok.py` → `("warning", "tests; 1 Python file outside: server.py", hint)`;
  hint mentions `packages.find` and `script-directories`.
- `test_src_and_tools_is_ok_and_names_outside_files`: `src/pkg/a.py`,
  `tools/b.py`, `tools/c.py`, plus root files `z1.py` … `z5.py` → `ok`, message
  exactly `src; 7 Python files outside: tools/ (2), z1.py, z2.py, z3.py, z4.py, +1 more`
  (6 groups sorted by name, cap 5).
- `test_script_directories_are_covered`: `src/`, `tools/x.py` and
  `[tool.mcp-tools-py] script-directories = ["tools"]` → `("ok", "src, tools", None)`.
- `test_flat_layout_has_nothing_outside`: `where = ["."]`, root `server.py`,
  `tests/t.py` → `ok`, message `"., tests"`, no "outside".
- `test_no_folder_is_error`: no `src/`, no `tests/` → `error`, message starts
  with `Error resolving target directories:`.
- `test_not_a_repo_shows_only_folders`: `src/`, root `server.py`, no
  `git init`, `GIT_CEILING_DIRECTORIES` set as in step 1 →
  `("ok", "src", None)`.
- `test_git_not_installed_shows_only_folders`: `src/`, root `server.py`;
  patch `mcp_tools_py.utils.python_layout.execute_command` to return a
  `CommandResult(return_code=1, stdout="", stderr="", timed_out=False,
  execution_error="git not found")` → `("ok", "src", None)`. Needs no real
  git, so no `skipif`.

Slow or integration tests: none.
