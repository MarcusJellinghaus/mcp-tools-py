# Summary — #333 pylint: load-aware `--jobs`, sized like pytest's `-n auto`

## Goal

pylint runs single-process today (`get_pylint_results` passes no `--jobs`). On
Windows, size pylint's `--jobs` from the sampled CPU load the way
`code_checker_pytest/workers.py` sizes pytest-xdist's `-n auto`, with a user
setting `pylint_workers`, explicit project/caller choices winning, and a
`workers: …` note in the output. Applies to `run_pylint_check` and `check@full`
(both go through `get_pylint_results`).

## Behaviour (decided in the issue)

Precedence for one pylint run (first match wins; 1 and 2 add no `--jobs` and
never sample the CPU):

1. `--jobs` / `-j` in `extra_args` (spellings: `--jobs N`, `--jobs=N`, prefixes
   `--j`/`--jo`/`--job` with or without `=`, `-j N`, `-jN`).
2. `jobs` in the project's `pyproject.toml`: directly under `[tool.pylint]` or
   in any `[tool.pylint.*]` sub-table.
3. `pylint_workers` in `~/.mcp_coder/config.toml` `[mcp_tools_py]`:
   - `"all"` → `--jobs=0` (pylint's own CPU detection)
   - integer `N` → `--jobs=max(N, 1)` (`0` = serial; never `--jobs=0` for serial)
   - `"auto"` (default, also on a missing/invalid value) → step 4
4. `auto`: on Windows `min(workers_for(logical, idle), 4)`, `0` → `--jobs=1`;
   sampling failed or not Windows → no `--jobs` (pylint's default, serial).

The automatic `--jobs=N` is placed **before** `extra_args`, so a caller's
`--jobs` in a spelling detection misses still wins (last one wins in pylint).

Notes (`workers: <shown> (<reasons>[; ignored <problem>])`):

| Case | Note | Argument |
|---|---|---|
| auto, Windows | `workers: 4 (auto, Windows, CPU load 48 %)` | `--jobs=4` |
| auto, Windows, serial | `workers: serial (auto, Windows, CPU load 92 %)` | `--jobs=1` |
| auto, sampling failed | `workers: pylint default (auto, Windows, CPU load unavailable)` | none |
| auto, not Windows | `workers: pylint default (auto, not Windows)` | none |
| `"all"` | `workers: all CPUs (all, config.toml)` | `--jobs=0` |
| integer | `workers: 6 (config.toml)`, `workers: serial (config.toml)` | `--jobs=6`, `--jobs=1` |
| `extra_args` | `workers: --jobs=2 (extra_args)` | none (caller's own) |
| pyproject | `workers: jobs = 2 (pyproject.toml)` | none (pylint reads it) |

Output placement:

- `run_pylint_check`: note, blank line, then the existing reply (also on errors).
- `check@*`: note appended to pylint's summary part, one line:
  `pylint found no issues. workers: 4 (auto, Windows, CPU load 48 %)`.
- `PythonToolkit.verify()`: new `pylint_workers` item for `action` `None` and
  `"check"`.

Timeouts are unchanged.

## Architectural / design changes

- **New shared module `mcp_tools_py/utils/cpu_workers.py`.** The
  tool-independent part of `code_checker_pytest/workers.py` moves here:
  CPU sampling (`_get_system_times`, `_is_windows`, `idle_fraction`,
  `sample_idle`, `workers_for`), the config reader parametrised by key
  (`_config_path`, `_is_valid`, `WorkersSetting`, `read_workers_setting(key)`,
  `workers_verify(key)`), the shared Windows branch `load_based_count()` and the
  note renderer `workers_line(...)`. Required because tach/import-linter keep
  `code_checker_*` siblings independent; both may depend on `utils`.
- **Single patch seam.** `_is_windows`, `_get_system_times` and `_config_path`
  are only called inside `utils/cpu_workers.py`, so the autouse test fixture
  patches one module path and isolates both pytest and pylint sizing.
- **`code_checker_pytest/workers.py` keeps only pytest-specific logic**
  (`ENV_KEY`, presets, `-n` scope, `resolve_workers`). The
  `read_pytest_workers` / `pytest_workers_verify` wrappers are removed; callers
  use `read_workers_setting("pytest_workers")` / `workers_verify("pytest_workers")`.
- **New `code_checker_pylint/jobs.py`**: `resolve_pylint_jobs(project_dir,
  extra_args) -> (jobs_arg | None, note)` — detection of explicit choices plus
  the setting/auto mapping. Never raises.
- **`PylintResult.workers_note: str | None = None`** (new last field), set on
  every return of `get_pylint_results` after target validation.
- **`get_pylint_prompt` returns `(prompt, workers_note)`** instead of
  `prompt`; its only production caller is `run_pylint_check`.
- No change to `tach.toml` or `.importlinter`.

## Files

Created:

- `src/mcp_tools_py/utils/cpu_workers.py`
- `src/mcp_tools_py/code_checker_pylint/jobs.py`
- `tests/test_cpu_workers_sampling.py` (moved from `tests/test_code_checker_pytest/test_workers_cpu.py`)
- `tests/test_cpu_workers_config.py` (moved from `tests/test_code_checker_pytest/test_workers_config.py`)
- `tests/test_code_checker_pylint/test_jobs.py`
- `tests/test_code_checker_pylint/test_runner_jobs.py`

Modified:

- `src/mcp_tools_py/code_checker_pytest/workers.py`
- `src/mcp_tools_py/code_checker_pylint/models.py`
- `src/mcp_tools_py/code_checker_pylint/runners.py`
- `src/mcp_tools_py/code_checker_pylint/reporting.py`
- `src/mcp_tools_py/checker_tools/pylint_tool.py`
- `src/mcp_tools_py/toolkit_checks.py`
- `src/mcp_tools_py/toolkit.py`
- `tests/conftest.py`
- `vulture_whitelist.py`
- `tests/test_code_checker_pytest/test_workers_resolve.py`
- `tests/test_code_checker_pylint/test_reporting.py`, `tests/test_code_checker_pylint/test_reporting_budget.py`
- `tests/test_checker_tools.py`, `tests/test_server_params.py`
- `tests/test_toolkit_check.py`, `tests/test_toolkit_verify.py`
- `docs/user-config.md`, `docs/upgrade-notes.md`, `docs/architecture/architecture.md`, `docs/README.md`

## Steps

1. Move the shared sampling/config code to `utils/cpu_workers.py` (pytest behaviour unchanged).
2. `code_checker_pylint/jobs.py` + wire `--jobs` and `workers_note` into `get_pylint_results`.
3. Show the note: `run_pylint_check` (prepended) and `check@*` (appended to the summary).
4. `pylint_workers` verify item.
5. Docs and upgrade note.

## Note on #330

#330 (open) also adds a defaulted last field (`timed_out`) to `PylintResult`
and edits `_run_pylint`. No code dependency; if it lands first, add
`workers_note` after its field and keep its summary handling.
