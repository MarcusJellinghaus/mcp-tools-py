# Step 1 — Shared CPU-workers module under `utils/` (no behaviour change)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step
> (`pr_info/steps/step_1.md`) only. Move the tool-independent sampling and
> config-reading code from `code_checker_pytest/workers.py` into a new
> `utils/cpu_workers.py`, adapt the pytest module, the toolkit's verify call and
> the tests. pytest sizing, its notes and its verify item must behave exactly
> as before. Update tests first (moved/parametrised), then the code. One commit.

## WHERE

- Create `src/mcp_tools_py/utils/cpu_workers.py`
- Modify `src/mcp_tools_py/code_checker_pytest/workers.py`
- Modify `src/mcp_tools_py/toolkit.py` (import + verify call only)
- Modify `tests/conftest.py`
- Move (use `move_file`, keeps history):
  - `tests/test_code_checker_pytest/test_workers_cpu.py` → `tests/test_cpu_workers_sampling.py`
  - `tests/test_code_checker_pytest/test_workers_config.py` → `tests/test_cpu_workers_config.py`
- Modify `tests/test_code_checker_pytest/test_workers_resolve.py`
- Modify `vulture_whitelist.py`: the autouse-fixture entry `_isolate_pytest_workers`
  (line 69) becomes `_isolate_cpu_workers`, following the rename below

## WHAT — `utils/cpu_workers.py`

Moved unchanged from `code_checker_pytest/workers.py`:

```python
SystemTimes = tuple[int, int, int]
VALID_VALUES_HINT: str          # same text as today
_CONFIG_FILE_HINT: str
_SECTION = "mcp_tools_py"
_SAMPLES = 5

@dataclass(frozen=True)
class WorkersSetting:            # value, in_config, problem — unchanged
def _config_path() -> Path
def _is_valid(value: object) -> bool
def _is_windows() -> bool
def _get_system_times() -> SystemTimes | None
def idle_fraction(before: SystemTimes, after: SystemTimes) -> Fraction | None
def sample_idle(interval: float = 0.1) -> Fraction | None
def workers_for(logical: int, idle: Fraction) -> int
```

Generalised / new:

```python
def read_workers_setting(key: str) -> WorkersSetting
    # today's read_pytest_workers with _KEY replaced by `key`
    # (problem text: f"{key} = {json.dumps(value, default=str)} in config.toml")
def workers_verify(key: str) -> tuple[Literal["ok", "warning"], str, str | None]
    # today's pytest_workers_verify; hint chosen by problem.startswith(key)
def load_based_count() -> tuple[int | None, str]
    # the "auto" branch of today's _auto_count
def workers_line(setting: WorkersSetting, shown: str, *reasons: str) -> str
    # today's _line, unchanged output
```

## ALGORITHM — `load_based_count`

```
if not _is_windows(): return None, "auto, not Windows"
idle, logical = sample_idle(), os.cpu_count()
if idle is None or logical is None: return None, "auto, Windows, CPU load unavailable"
load = round(100 * (1 - idle))
return workers_for(logical, idle), f"auto, Windows, CPU load {load} %"
```

## HOW

- `code_checker_pytest/workers.py` keeps `ENV_KEY`, `WorkersPlan`, `_AUTO_VALUES`,
  `_AUTO_ONLY`, `_XDIST_DEFAULT`, `_SOURCE_LABELS`, `_is_env_key`, `_preset`,
  `_with_count`, `_shown`, `_not_auto_note`, `_preset_plan`, `_auto_count`,
  `resolve_workers`. It imports `WorkersSetting`, `read_workers_setting`,
  `load_based_count`, `workers_line` from `mcp_tools_py.utils.cpu_workers`.
  - `_KEY = "pytest_workers"` stays (used by `_AUTO_ONLY` text and the reader call).
  - `_auto_count`: `"all"` and integer branches unchanged; otherwise
    `return load_based_count()`.
  - `resolve_workers` calls `read_workers_setting(_KEY)`; `_line` calls become
    `workers_line`.
  - Remove `read_pytest_workers`, `pytest_workers_verify`, the moved functions
    and now-unused imports (`ctypes`, `json`, `sys`, `time`, `tomllib`,
    `Fraction`, `pairwise`, `Path`, `Literal`, `get_user_app_data_dir`).
- Neither `_is_windows`, `_get_system_times` nor `_config_path` may be imported
  into another module: they are only called inside `cpu_workers.py`, so one
  patch target isolates every caller.
- `toolkit.py`: replace `pytest_workers_verify` import/call with
  `from mcp_tools_py.utils.cpu_workers import workers_verify` and
  `VerifyItem("pytest_workers", *workers_verify("pytest_workers"))`.

## Tests (update first)

- `tests/conftest.py`:
  - `_WORKERS = "mcp_tools_py.utils.cpu_workers"`; rename the autouse fixture
    `_isolate_pytest_workers` → `_isolate_cpu_workers` (docstring: never read the
    developer's config or sample the real CPU, for every tool).
  - `user_config` fixture patches the same module.
  - Move the `windows` fixture from `test_workers_resolve.py` into conftest,
    patching `cpu_workers._is_windows`, `cpu_workers.sample_idle` and
    `"mcp_tools_py.utils.cpu_workers.os.cpu_count"` (24 CPUs, default idle 1/2;
    returns the `set_idle(idle) -> MagicMock` callable). Step 2 reuses it.
- `tests/test_cpu_workers_sampling.py`: imports and `monkeypatch.setattr`
  targets switch to `mcp_tools_py.utils.cpu_workers`; tests unchanged otherwise.
- `tests/test_cpu_workers_config.py`: import from `cpu_workers`; logger name
  `mcp_tools_py.utils.cpu_workers`; parametrise the reader and verify classes
  over `key` in `("pytest_workers", "pylint_workers")` (TOML text and expected
  problem strings use `key`); calls become `read_workers_setting(key)` /
  `workers_verify(key)`. Add one test that the other key is ignored (a file
  with only `pytest_workers = 4` reads `pylint_workers` as default `auto`).
- `tests/test_code_checker_pytest/test_workers_resolve.py`: drop the local
  `windows` fixture and `_CPU_COUNT` constant (use the conftest fixture; the
  `test_cpu_count_unavailable` patch target becomes
  `"mcp_tools_py.utils.cpu_workers.os.cpu_count"`). Expected notes unchanged.
- `tests/test_toolkit_verify.py` must pass unchanged.

## DATA

No new data structures; `WorkersSetting` moves as is.
