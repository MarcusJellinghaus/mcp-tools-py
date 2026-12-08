# Step 1 — Raise the tach floor to >=0.33.3

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` exactly. Change only the tach dependency line in `pyproject.toml` and add the reason comment shown below. Change nothing else in `pyproject.toml` and touch no other file. Run pylint, pytest (`markers=["not integration"]`) and mypy, then format the code and commit `pyproject.toml` as a single commit.

## WHERE

- `pyproject.toml`, `[project] dependencies` list (currently line 41: `"tach>=0.15.0",`)

## WHAT

No functions or signatures. This is a dependency declaration change only.

Replace:

```toml
    "tach>=0.15.0",
```

with:

```toml
    # >=0.33.3: first version whose pytest plugin survives -p no:cacheprovider (tach PR #908).
    "tach>=0.33.3",
```

The comment copies the existing `import-linter` floor comment (`# >=2.12: first version …`) a few lines above.

## HOW

- No imports, decorators or integration points change.
- Leave the `"tach"` entry in the deptry `DEP002` ignore list untouched.

## ALGORITHM

None. Single-line text edit.

## DATA

None. Install metadata for `mcp-tools-py` now requires `tach>=0.33.3`.

## Precondition

- If `pyproject.toml` does not contain the exact line `"tach>=0.15.0",` in `[project] dependencies`, write one line to `pr_info/.blocked.txt` and stop.

## Tests

No new test (see summary). Verification uses the existing suite:

1. `mcp__mcp-tools-py__run_pylint_check`
2. `mcp__mcp-tools-py__run_pytest_check(markers=["not integration"])`
3. `mcp__mcp-tools-py__run_mypy_check`

All three must pass. If any fails because of this change, write one line to `pr_info/.blocked.txt` and stop.

## Commit

1. `mcp__mcp-tools-py__run_format_code`
2. `mcp__mcp-workspace__git_commit(paths=["pyproject.toml"], message="chore(deps): raise tach floor to >=0.33.3\n\ntach 0.33.0-0.33.2's pytest plugin crashes under -p no:cacheprovider (fixed in tach PR #908).")`
