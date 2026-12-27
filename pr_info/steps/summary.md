# Summary: CI runs the tests on Windows and on Python 3.14 (#367)

Part of epic #364 (safety net). Every CI job runs on `ubuntu-latest` with Python 3.11
today. This change adds:

- a second `mypy` run with `--platform win32`, inside the existing `mypy` check;
- one new matrix job with two rows, `unit-tests-windows` (Windows, 3.11) and
  `unit-tests-py314` (Linux, 3.14), unit tests only.

## Architectural / design changes

CI only, no change to `src` or `tests` (unless the first CI run on 3.14 shows a need).

- **mypy:** the `mypy` row in `push-checks` runs mypy twice: once for the runner's platform
  (Linux), once with `--platform win32`. The check name stays `mypy`, so required checks are
  unchanged.
- **New job `unit-tests-platforms`:** a matrix with explicit row names
  (`unit-tests-windows`, `unit-tests-py314`), `fail-fast: false`.
  - When: same events as `pr-checks` (PR, main push, manual start).
  - Skipped when `lowest-deps` is true: old minimum versions may have no packages for 3.14.
  - Install: `uv pip install --system ".[dev]"`. `[tool.uv.sources]` already points the
    sibling packages to GitHub, and no test or source file imports `mcp_coder`, so the
    `read_github_deps.py --specs` / `mapfile` install of the other jobs isn't needed.
  - Steps: checkout → uv → Python → install → `pytest -rs -m "not integration"`. The
    commands are identical in PowerShell (Windows default) and bash: no `shell:` setting,
    no environment-info step (setup-python, setup-uv and the pytest header log the versions).
  - No coverage upload (the `coverage` job downloads everything named `coverage-data-*`),
    no startup-budget test.
- **Unchanged:** `unit-tests` and all other job names (they are required-check names); the
  pinned action versions are reused.

## Files to modify

| File | Change |
|------|--------|
| `.github/workflows/ci.yml` | `mypy` command (step 1); new job + header comment line (step 2) |
| `docs/architecture/architecture.md` | "CI Pipeline" section (steps 1 and 2) |
| `CONTRIBUTING.md` | list of checks under "PR Review Process" (steps 1 and 2) |

No files or folders are created.

## Steps

1. [step_1.md](./step_1.md): mypy also for the Windows platform.
2. [step_2.md](./step_2.md): unit tests on Windows/3.11 and Linux/3.14.

## After the steps (first CI run of the PR)

The Windows install and the suite on 3.14 are not tested locally; the first CI run shows them.

- Windows install fails → use the install step of `unit-tests` with `shell: bash`, and strip
  the Windows line endings: `mapfile -t SPECS < <(python tools/read_github_deps.py --specs | tr -d '\r')`.
- Unit tests fail on 3.14 → fix `src` or `tests` in this PR.
- Unit tests fail on Windows → fix the cause in `src` or `tests` in this PR, or skip the test
  with a stated reason (`pytest.mark.skipif(sys.platform == "win32", reason=...)`) and open a
  follow-up issue.
- A dependency has no package for 3.14 → use `"3.13"` (row name `unit-tests-py313`) and say so
  in the PR description. Also change 3.14 to 3.13 in the `ci.yml` header comment and job
  comment, and in the `architecture.md` and `CONTRIBUTING.md` lines added in step 2.
- PR description: the new checks block a merge only after the user adds `unit-tests-windows`
  and `unit-tests-py314` to the required checks in the GitHub settings.

## Related

- #369 changes the same `mypy` command (removes `--strict`, adds `tools/`). Whichever lands
  second adapts; the `win32` run always takes the same arguments as the first run.
