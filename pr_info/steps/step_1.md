# Step 1 — git helpers through `execute_command`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`.
> Write the test first, then change `rope_tools.py`. Keep the test short:
> `tests/test_refactoring/test_rope_tools.py` is close to the 750-line limit.
> This step is one commit.

## WHERE

- `src/mcp_tools_py/refactoring/rope_tools.py`: `_is_git_repo`, `_is_git_tracked`, imports
- `tests/test_refactoring/test_rope_tools.py`: one new test at the end of the file

## WHAT

Signatures stay the same:

```python
def _is_git_repo(project_dir: Path) -> bool: ...
def _is_git_tracked(project_dir: Path, file_path: str) -> bool: ...
```

## HOW

- Remove `import subprocess as _subprocess`.
- `execute_command` is already imported from `mcp_tools_py.utils.subprocess_runner`.
  Use it in both helpers with `cwd=str(project_dir)` and `timeout_seconds=5`.
- Remove the `try/except (OSError, TimeoutExpired)` blocks: `execute_command`
  doesn't raise for these cases.
- Change only the `Returns:` line of each docstring. It names the value returned
  when git is missing or times out (`False` for `_is_git_repo`, `True` for
  `_is_git_tracked`).

## ALGORITHM

```
_is_git_repo:
    result = execute_command(["git", "rev-parse", "--git-dir"], cwd, timeout_seconds=5)
    return result.return_code == 0            # timeout / start error -> non-zero -> False

_is_git_tracked:
    result = execute_command(["git", "ls-files", "--error-unmatch", file_path], cwd, timeout_seconds=5)
    return result.return_code == 0 or result.timed_out or result.execution_error is not None
```

## DATA

- Both helpers return `bool`; see the table in the summary.
- `CommandResult` fields used: `return_code`, `timed_out`, `execution_error`.

## TESTS

- `tests/test_refactoring/test_rope_tools.py`: one test, about 15 lines,
  parametrized over two `CommandResult`s:
  - timeout: `CommandResult(return_code=-1, stdout="", stderr="", timed_out=True, execution_error="timed out")`
  - git missing: `CommandResult(return_code=1, stdout="", stderr="", timed_out=False, execution_error="FileNotFoundError: git")`

  The test monkeypatches `mcp_tools_py.refactoring.rope_tools.execute_command`
  with `lambda *_a, **_k: result`, then asserts
  `_is_git_repo(tmp_path) is False` and `_is_git_tracked(tmp_path, "x.py") is True`.
  Import `_is_git_repo` and `_is_git_tracked` in the existing import block of
  `rope_tools`.
- Integration test that exercises this step:
  `tests/test_refactoring/test_integration.py::test_move_module_in_git_repo_with_untracked_files`
  (marker `integration`; real git path, untracked file → "not tracked by git"). Run it.
