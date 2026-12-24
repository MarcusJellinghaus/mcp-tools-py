# Step 1: `list_python_files` — git listing and filtering

Read [summary.md](summary.md) first.

## LLM prompt

> Implement step 1 of `pr_info/steps/summary.md` as described in
> `pr_info/steps/step_1.md`. Write the tests first, then the code. Keep it
> minimal; one commit for this step.

## WHERE

- New: `src/mcp_tools_py/utils/python_layout.py`
- New: `tests/test_python_layout.py`

## WHAT

```python
"""Python files outside the folders the checks cover, for PythonToolkit.verify."""

_GIT_TIMEOUT = 30  # seconds

def list_python_files(project_dir: Path) -> list[str] | None:
    """The project's Python files as git sees them, in POSIX form.

    Tracked files (also those matching .gitignore) plus untracked files
    not ignored. Skips files in dotted folders, in folders containing
    pyvenv.cfg, and files deleted from the working tree.

    Returns:
        Sorted project-relative POSIX paths; None when git is missing,
        project_dir is not a git repository, git fails or times out.
    """
```

## HOW

- Import `execute_command` from `mcp_tools_py.utils.subprocess_runner` (never
  `mcp_coder_utils` directly).
- Command: `["git", "ls-files", "-z", "--cached", "--others",
  "--exclude-standard", "--", "*.py"]`, `cwd=str(project_dir)`,
  `timeout_seconds=_GIT_TIMEOUT`.

## ALGORITHM

```
result = execute_command(cmd, cwd=project_dir, timeout_seconds=_GIT_TIMEOUT)
if result.timed_out or result.execution_error or result.return_code != 0: return None
paths = sorted(set(p for p in result.stdout.split("\0") if p))   # set: merge stages repeat a path
keep each p where folders = PurePosixPath(p).parts[:-1]:
    no folder starts with "."; no prefix folder has pyvenv.cfg; (project_dir / p).is_file()
return keep
```

## DATA

`list[str]` of POSIX paths relative to `project_dir`, e.g.
`["server.py", "tests/ok.py", "tools/a.py"]`, or `None`.

## TESTS

`tests/test_python_layout.py` (real `git` in `tmp_path`; `git init` and
`git add` only, no commit, so no git identity is needed). Small helper
`_git(root, *args)` using `subprocess.run(..., check=True, capture_output=True)`.
Tests that need a real `git` binary are marked
`pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")`
(skip, don't fake — `.claude/knowledge_base/python.md`).

- `test_lists_tracked_and_untracked_files`: root `server.py` (untracked),
  `tests/ok.py` (added) → both listed, sorted, POSIX form; a `README.md` is
  not listed.
- `test_filters_ignored_venv_and_deleted_files`:
  - `.gitignore` with `ignored.py` and `kept.py`; untracked `ignored.py` → not
    listed; `kept.py` added with `git add -f` → listed.
  - `.venv/lib/x.py` and `.github/s.py` → not listed.
  - `venv/pyvenv.cfg` plus `venv/lib/y.py` → not listed.
  - `gone.py` added, then deleted from disk → not listed.
- `test_not_a_repo_is_none`: no `git init`;
  `monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))` so a
  parent repository can't be found → `None`.

Slow or integration tests: none.
