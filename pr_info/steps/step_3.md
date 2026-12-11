# Step 3 — One diagnostic collection: `collect_markers.py` + `collect_marks`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md`
> only. TDD: write the tests first, then the script and the function. Run
> mypy, ruff, lint-imports and the pytest file named below, then
> `run_format_code`, then commit this step as one commit.

## WHERE

- `src/mcp_tools_py/utils/target_scripts/collect_markers.py`: **new**.
- `src/mcp_tools_py/utils/target_scripts/__init__.py`: extend the docstring
  with one sentence saying `collect_markers.py` also imports pytest, which the
  target environment provides.
- `src/mcp_tools_py/toolkit_pytest.py`: a new public function `collect_marks`.
- `tests/test_toolkit_markers.py`: a new class `TestCollectMarks`.

## WHAT

### Script `collect_markers.py` (stdlib + pytest only)

```python
"""Collect tests under pytest and write each test's marker names as JSON.

Usage: collect_markers.py OUT_FILE [PYTEST_ARG ...]
Run by absolute path with cwd = the project directory.
"""

_marks: dict[str, list[str]] = {}

def pytest_collection_finish(session: Any) -> None:  # pytest hook
    """Record the marker names of every selected item."""

def main(argv: list[str]) -> int:
    """Run the collection, write `_marks` to argv[1]; return pytest's exit code."""

if __name__ == "__main__":
    sys.exit(main(sys.argv))
```

### `toolkit_pytest.py`

```python
_COLLECT_SCRIPT = Path(__file__).parent / "utils" / "target_scripts" / "collect_markers.py"
_MARKS_FAILED = "could not collect the tests' markers"

def collect_marks(
    context: ToolContext, names: list[str], extra_args: list[str]
) -> dict[str, list[str]] | str:
    """Marker names per collected test carrying any of `names`, by one collection.

    Returns:
        {nodeid: marker names}, or a one-line message starting with
        `_MARKS_FAILED` on timeout, run failure, an exit code other than 0/5,
        or an unreadable output file.
    """
```

## HOW

- The script runs by path because mcp_tools_py isn't installed in the target
  environment (precedent: `probe.py`). It imports nothing from mcp_tools_py,
  which the `target-scripts-stdlib-only` contract enforces.
- `main` sets `sys.path[0] = os.getcwd()` before `import pytest`, the way
  `python -m pytest` puts the project dir on the path. Then it calls
  `pytest.main([*argv[2:], "--collect-only", "-q"], plugins=[sys.modules[__name__]])`.
  The module-level `pytest_collection_finish` is the hook.
- pytest-xdist turns itself off under `--collect-only`, so the hook sees every
  item in-process.
- `collect_marks` uses `execute_command` from `mcp_tools_py.utils.subprocess_runner`,
  `resolve_test_paths` from `mcp_tools_py.utils.project_config`, and
  `tempfile.TemporaryDirectory(ignore_cleanup_errors=True)` for the output file.

## ALGORITHM

```
script: hook -> _marks[item.nodeid] = sorted({m.name for m in item.iter_markers()}) for item in session.items
        main -> code = pytest.main(...); json.dump(_marks, open(argv[1], "w", encoding="utf-8")); return int(code)
collect_marks:
  paths = resolve_test_paths(project_dir, context.test_folder)[0]   (ValueError -> f"{_MARKS_FAILED}: {e}")
  cmd = [interpreter, _COLLECT_SCRIPT, out, "-m", " or ".join(names), "--rootdir", project_dir, *abs paths, *extra_args]
  r = execute_command(cmd, cwd=project_dir, timeout_seconds=context.resolve_timeout("pytest"),
                      env={"PATH": f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}"})
  timed_out / execution_error / return_code not in (0, 5) -> f"{_MARKS_FAILED}: <cause, last non-empty output line>"
  return json.loads(out file)        (OSError/ValueError -> f"{_MARKS_FAILED}: no marker data")
```

The explicit `-m` overrides any `-m` in the project's `addopts`, exactly as the
real group run's `-m` does.

## DATA

On success, `dict[str, list[str]]`; on failure, a one-line `str`.

## Tests (write first), in `tests/test_toolkit_markers.py`, class `TestCollectMarks`

Use `ToolContext(project_dir=tmp_path, environment=PythonEnvironment.resolve())`
(see `_build_context` in `toolkit.py`).

1. Real run. Write a temporary project:
   - `pyproject.toml` registering `integration` and `git_integration`;
   - `tests/test_x.py` with a function marked `integration`, a class marked
     `git_integration` whose method also has `@pytest.mark.claude_cli_integration`,
     a module that uses `pytestmark = pytest.mark.integration`, and one
     unmarked test.

   Call `collect_marks(ctx, ["integration", "git_integration"], ["-o", "strict_markers=false"])`.
   Expected: exactly the marked tests come back, with class-level and
   `pytestmark` markers included, and the unmarked test is absent.
2. Real run where nothing carries the names → `{}`, because exit 5 counts as
   success.
3. Failure: patch `mcp_tools_py.toolkit_pytest.execute_command` to return
   `make_command_result(return_code=2, stdout="E   ImportError: boom")` from
   `tests.conftest`. The result is a `str` starting with "could not collect the tests' markers".
4. Timeout: the patched result has `timed_out=True`, and the returned str
   mentions "timed out".

## Checks

- `run_pytest_check(markers=["not integration"], extra_args=["tests/test_toolkit_markers.py"])`
- mypy, ruff, `run_lint_imports_check`. Also `run_vulture_check`: if vulture
  flags `pytest_collection_finish`, add it to `vulture_whitelist.py`.
