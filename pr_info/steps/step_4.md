# Step 4 — Config-problem note on explicit-path runs

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_4.md`) only.
Steps 1–3 are done: `resolve_test_paths` returns the config-problem note on fallback runs, and
`locate_pytest_config` (`mcp_tools_py.utils.pytest_config_file`) sets `problem` for an INI winner
or both pyproject tables. Use TDD: write the tests listed below first, then the implementation.
Finish with the project's checks passing and one commit.

## WHERE

- `src/mcp_tools_py/utils/project_config.py`: new `pytest_config_problem`
- `src/mcp_tools_py/code_checker_pytest/runners.py`: `check_code_with_pytest` (~line 517) and its
  `test_paths_note` docstring line
- Tests: `tests/test_project_config.py`, `tests/test_code_checker_pytest/test_test_paths_runner.py`

## WHAT

The issue asks for a message on every test run when an INI file wins. Runs given an explicit path
(`--test-folder` / `test_folder`, or test paths in `extra_args`, i.e.
`skip_default_test_folder=True`) skip `resolve_test_paths`'s fallback, so they need the note too.

```python
# utils/project_config.py
def pytest_config_problem(project_dir: str) -> str | None:
    """The problem of the project's pytest config: an INI file wins, or both pyproject
    tables are set. None when the config is fine or can't be read. Never raises."""
```

`check_code_with_pytest`:

```python
if skip_default_test_folder or test_folder is not None:
    note = pytest_config_problem(project_dir)
else:
    _, note = resolve_test_paths(project_dir, test_folder)
```

## HOW

- `pytest_config_problem` uses `locate_pytest_config` with the lazy loader
  `lambda: read_pyproject_tool_tables(Path(project_dir))`, as in steps 1–3.
- It catches `(ValueError, OSError)` and returns None: an explicit-path run that works today
  (e.g. next to an invalid `pyproject.toml`) must not turn into an error. pytest itself reports
  an invalid `pytest.toml`; verify reports both cases (step 3).
- `runners.py` imports `pytest_config_problem` next to `resolve_test_paths`.
- The note is the `problem` text as is: it names the file and says to move the config into
  `pyproject.toml` (recommended) or `pytest.toml`. No "Running 'tests'" suffix, since the run
  uses the given path.
- Update the `test_paths_note` docstring line: also set when the pytest config is not read, on
  every run.

## ALGORITHM

```
pytest_config_problem(project_dir):
    root = Path(project_dir)
    try: return locate_pytest_config(root, lambda: read_pyproject_tool_tables(root)).problem
    except (ValueError, OSError): return None
```

## DATA

- `test_paths_note` on an explicit-path run: the `problem` string, or None (as today) when the
  config is fine or unreadable.
- Fallback runs keep step 1's `f"{problem}. Running 'tests'."`.

## Tests (write first)

`tests/test_project_config.py` (`pytest_config_problem`), parametrised:
- `pytest.ini` → message naming `pytest.ini`, mentioning `pyproject.toml` and `pytest.toml`.
- `setup.cfg [tool:pytest]` only → names `setup.cfg`.
- `[tool.pytest.ini_options]` only, or `pytest.toml` with `[pytest]` → None.
- Invalid `pytest.toml`, and invalid `pyproject.toml` with no dedicated file → None, no raise.

`tests/test_code_checker_pytest/test_test_paths_runner.py` (`run_tests` patched as in the
existing tests), project with `pytest.ini` and a `tests` folder:
- `check_code_with_pytest(..., test_folder="tests")` → `test_paths_note` names `pytest.ini`
  and does not contain "Running 'tests'".
- `check_code_with_pytest(..., extra_args=["tests/test_a.py"], skip_default_test_folder=True)`
  → same note.
- A `pyproject.toml`-only project with `test_folder="tests"` → `test_paths_note is None`.
- An invalid `pyproject.toml` with `test_folder="tests"` → `test_paths_note is None` and the
  run result is not an error.
