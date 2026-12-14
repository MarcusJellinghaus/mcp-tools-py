# Summary: pylint only in CI, ruff while developing (#336)

Propagation of MarcusJellinghaus/mcp_coder#1860 (PR mcp_coder#1880) to this repo.
The toolkit side (pylint leaves `check@quick` / `check@standard`) was done in #335 (PR #339).

## Design changes

- **Who checks what, when:**
  - pylint → CI only, on **every push** (moves from `pr-checks` to `push-checks`), run with `--jobs 0`. GitHub runners aren't shared, and parallel runs give the same results.
  - ruff → picks up pylint's E/W checks for local development by selecting `PLE` and `PLW`. Not `PL` as a whole: that would also enable `PLR`, the refactor category that is off here.
- **Overlap handling:** pylint `W0603` (global-statement) is disabled as "owned by ruff PLW0603", the same pattern as the existing `W0611` → ruff `F401` entry. This keeps the config aligned with mcp_coder.
- **CI layout:** after the move, `pr-checks` holds only tach and deptry. The `ci.yml` header is rewritten to match mcp_coder.
- **Rules text:** CLAUDE.md, CONTRIBUTING.md and architecture.md say pylint runs in CI, not in the local gates. `python.md` is re-copied from mcp_coder `main`.
- No runtime behaviour changes. The only source edits are two loop-variable renames (`PLW2901`).

## Measured ruff hits

`run_ruff_check(select=["PLE", "PLW"], target_directories=["src", "tests", "tools"])` → 2 × `PLW2901`:
- `src/mcp_tools_py/code_checker_mypy/parsers.py:26`
- `src/mcp_tools_py/code_checker_pytest/report_extras.py:85`

## Files modified

| File | Step | Change |
|------|------|--------|
| `pyproject.toml` | 1 | ruff `select`: `PLE`, `PLW` (drop `PLW1510`, `PLE2502`); pylint `disable`: add `W0603` |
| `src/mcp_tools_py/code_checker_mypy/parsers.py` | 1 | rename loop variable |
| `src/mcp_tools_py/code_checker_pytest/report_extras.py` | 1 | rename loop variable |
| `.github/workflows/ci.yml` | 2 | pylint → `push-checks` with `--jobs 0`; header lines |
| `.claude/CLAUDE.md` | 3 | pylint rule |
| `docs/architecture/architecture.md` | 3 | CI Pipeline bullets |
| `CONTRIBUTING.md` | 3 | "Run pylint" step |
| `.claude/knowledge_base/python.md` | 3 | replaced by mcp_coder `main` copy |

No files are created or deleted, apart from `pr_info/`.

## Constraints (from the issue)

- Don't copy bare issue numbers from mcp_coder; write `mcp_coder#1860`, `mcp_coder#1163`.
- Don't edit `check_instructions` in `toolkit.py`, `docs/upgrade-notes.md`, or architecture.md's Conventions line; #335 already did those.
- `--jobs 0` goes on the CI command, not into `pyproject.toml`.
- Enabling `PLE`/`PLW` and fixing the hits happen in the same commit (step 1).
- TDD: no new tests. Nothing here adds behaviour, and no test pins the ruff `select` list, the `ci.yml` layout or the docs text. The two renames are covered by the existing tests (`tests/test_code_checker_mypy/test_parsers.py`, `tests/test_code_checker_pytest/test_report_extras.py`).

## Steps

1. `step_1.md`: ruff `PLE`/`PLW`, pylint `W0603`, fix the 2 `PLW2901` hits
2. `step_2.md`: CI: pylint on every push with `--jobs 0`, header lines
3. `step_3.md`: rules text: CLAUDE.md, architecture.md, CONTRIBUTING.md, python.md

## After merge (manual, not part of the steps)

- A feature-branch push shows the `pylint` job running `--jobs 0`.
- GitHub → Settings → Rules: if required checks are on, `pylint` is listed and reports on the head commit.
