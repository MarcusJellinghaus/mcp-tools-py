# Summary — Raise tach floor to >=0.33.3 (issue #318)

## Goal

Raise the `tach` floor in `pyproject.toml` from `>=0.15.0` to `>=0.33.3`. Fresh installs can then no longer pick tach 0.33.0–0.33.2. In those versions the pytest plugin reads `config.cache` without checking that it exists, so it crashes with an `INTERNALERROR` under `-p no:cacheprovider`. The scratch-probe recipe in `.claude/CLAUDE.md` and this repo's integration tests (`tests/test_subprocess_tracing.py`, `tests/test_repo_pytest_config.py`) both pass that flag. The bug was fixed upstream in tach PR #908 (v0.33.3).

## Architectural / design changes

None. This change only tightens the dependency declaration:

- `tach` stays a runtime dependency, so the new floor applies to every install of `mcp-tools-py`, including mcp_coder through `mcp-coder[python]`.
- No source code, tool behaviour, scratch-probe recipe or `run_pytest_check` change. The bug is fixed upstream, so a `-p no:tach` workaround would be dead weight.
- The `"tach"` entry in deptry's `DEP002` ignore list stays. tach is installed for its CLI and pytest plugin and is never imported.

## Files created / modified

| File | Change |
|------|--------|
| `pyproject.toml` | Modified: `[project] dependencies` changes `"tach>=0.15.0"` to `"tach>=0.33.3"`, with a one-line reason comment above it |

No other file pins tach (`.github/requirements/`, CI workflows, docs; there is no lock file). No folders or modules are created.

## Tests

No new test, as the issue decides. Reproducing the crash depends on git state, and the guard lives in tach's code. The existing pylint, pytest and mypy checks must pass.

## Steps

1. `step_1.md`: raise the tach floor in `pyproject.toml` with a reason comment. One commit.
