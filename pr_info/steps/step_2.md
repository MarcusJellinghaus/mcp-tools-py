# Step 2 — Resolve pylint's `--jobs` and pass it in `get_pylint_results`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step
> (`pr_info/steps/step_2.md`) only. Add `code_checker_pylint/jobs.py` with
> `resolve_pylint_jobs`, add `PylintResult.workers_note`, and make
> `get_pylint_results` put the resolved `--jobs=N` before `extra_args` and
> carry the note on every return after target validation. Write the tests
> first, then the code. Output formatting of the note is step 3. One commit.

## WHERE

- Create `src/mcp_tools_py/code_checker_pylint/jobs.py`
- Modify `src/mcp_tools_py/code_checker_pylint/models.py`
- Modify `src/mcp_tools_py/code_checker_pylint/runners.py`
- Create `tests/test_code_checker_pylint/test_jobs.py`
- Create `tests/test_code_checker_pylint/test_runner_jobs.py`

## WHAT

`jobs.py`:

```python
_KEY = "pylint_workers"
_AUTO_CAP = 4
_JOBS_FLAG = re.compile(r"--j(?:o(?:bs?)?)?(?:=(?P<long>.*))?|-j(?P<short>.*)")

def _jobs_in_extra_args(extra_args: list[str] | None) -> str | None
def _jobs_in_pyproject(project_dir: str) -> str | None
def resolve_pylint_jobs(
    project_dir: str, extra_args: list[str] | None
) -> tuple[str | None, str]
    # (the "--jobs=N" argument or None, the workers: note); never raises
```

`models.py` — `PylintResult` gets a new **last** field:

```python
workers_note: str | None = None  # the `workers: ...` line of the run
```

(If `PylintResult` already has other defaulted fields, e.g. `timed_out` from
#330, add `workers_note` after them.)

## ALGORITHM

`_jobs_in_extra_args` (last match wins; `fullmatch` per token):

```
found = None
for i, arg in enumerate(args):
    m = _JOBS_FLAG.fullmatch(arg); if not m: continue
    value = m["long"] if m["long"] is not None else (m["short"] or None)
    found = value if value is not None else (args[i + 1] if i + 1 < len(args) else "")
return found
```

`_jobs_in_pyproject`: `read_pyproject_tool_tables(Path(project_dir))`
(from `utils.project_config`), catching `(ValueError, OSError)` → None; take
`tools["pylint"]` if a dict. pylint reads `jobs` both as a plain key directly
under `[tool.pylint]` and inside any sub-table (`[tool.pylint.main]` etc.), so:
if `pylint["jobs"]` exists and is not a dict, return `str(pylint["jobs"])`;
otherwise return `str(table["jobs"])` of the first dict sub-table containing
`"jobs"`; else None. Either way a project-set `jobs` means no `--jobs=N` is
added.

`resolve_pylint_jobs`:

```
setting = read_workers_setting(_KEY)
if (v := _jobs_in_extra_args(extra_args)) is not None: return None, workers_line(setting, f"--jobs={v}", "extra_args")
if (v := _jobs_in_pyproject(project_dir)) is not None: return None, workers_line(setting, f"jobs = {v}", "pyproject.toml")
if setting.value == "all": return "--jobs=0", workers_line(setting, "all CPUs", "all, config.toml")
if int: count, reason = setting.value, "config.toml"
else: count, reason = load_based_count(); if count is None: return None, workers_line(setting, "pylint default", reason); count = min(count, _AUTO_CAP)
jobs = max(count, 1); return f"--jobs={jobs}", workers_line(setting, "serial" if jobs == 1 else str(jobs), reason)
```

## HOW

- `jobs.py` imports `read_workers_setting`, `load_based_count`, `workers_line`
  from `mcp_tools_py.utils.cpu_workers` and `read_pyproject_tool_tables` from
  `mcp_tools_py.utils.project_config` (both allowed by tach/import-linter).
- `runners.get_pylint_results`: after the "no valid target directories" early
  return (which keeps `workers_note=None`, no sampling), call
  `jobs_arg, workers_note = resolve_pylint_jobs(project_dir, extra_args)`.
  Command: `[python, "-m", "pylint", "--output-format=json", *([jobs_arg] if
  jobs_arg else []), *(extra_args or []), *valid_directories]`.
  Pass `workers_note=workers_note` to every later `PylintResult(...)`
  (timeout, tool missing, execution error, parse error, success).
- Add `"jobs_arg"` to the existing "Starting pylint analysis" debug `extra`.

## Tests (first)

`tests/test_code_checker_pylint/test_jobs.py` (uses the conftest `windows`
and `user_config` fixtures; `tmp_path` as project dir):

- Default, not Windows → `(None, "workers: pylint default (auto, not Windows)")`.
- Windows auto, parametrised over idle with 24 CPUs:
  idle 1 → `--jobs=4` (capped), idle 29/100 → `--jobs=3`,
  idle 8/100 → `("--jobs=1", "workers: serial (auto, Windows, CPU load 92 %)")`.
- Windows, sampler returns None → `(None, "workers: pylint default (auto, Windows, CPU load unavailable)")`.
- Setting `"all"` → `("--jobs=0", "workers: all CPUs (all, config.toml)")`.
- Setting `0` and `1` → `--jobs=1`, `serial (config.toml)`; `6` → `--jobs=6` (no cap).
- Invalid value `"x"` on Windows → auto result with
  `; ignored pylint_workers = "x" in config.toml` appended.
- `extra_args` spellings, parametrised: `["--jobs", "2"]`, `["--jobs=2"]`,
  `["--job=2"]`, `["--jo", "2"]`, `["-j", "2"]`, `["-j2"]` → `(None,
  "workers: --jobs=2 (extra_args)")`; last of two wins; unrelated args
  (`["--disable=C"]`) → not detected. On Windows the sampler is not called.
- pyproject `[tool.pylint.main] jobs = 2` → `(None, "workers: jobs = 2 (pyproject.toml)")`,
  sampler not called; top-level `[tool.pylint]` `jobs = 2` (plain key, no
  sub-table) → same result, no `--jobs`; `extra_args` wins over pyproject;
  invalid TOML in pyproject → treated as not set.
- `pylint_workers` integer does not override pyproject `jobs`.

`tests/test_code_checker_pylint/test_runner_jobs.py` (patch
`mcp_tools_py.code_checker_pylint.runners.execute_command`, create `src/` in
`tmp_path`):

- With `resolve_pylint_jobs` patched to `("--jobs=3", "NOTE")` and
  `extra_args=["--disable=C"]`: the command is
  `[..., "--output-format=json", "--jobs=3", "--disable=C", "src"]` and
  `result.workers_note == "NOTE"`.
- With `(None, "NOTE")`: no `--jobs` token in the command.
- Note present on timeout, execution-error and parse-error results.
- No valid directories → `workers_note is None` and the resolver not called.
- Existing `tests/test_error_transparency.py` and
  `tests/test_code_checker_pylint_main.py` pass unchanged (autouse fixture:
  not Windows → no `--jobs`).

## DATA

- `resolve_pylint_jobs` → `tuple[str | None, str]`.
- `PylintResult.workers_note: str | None`.
