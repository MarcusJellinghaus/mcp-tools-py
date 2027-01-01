# Step 1: Linux CPU sampling with tests

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_1.md`. Implement step 1
> only, test-driven: write the tests first, then the code. Keep the change
> minimal. Do not edit the documentation files; that is step 2.

## WHERE

- `src/mcp_tools_py/utils/cpu_workers.py`
- `src/mcp_tools_py/code_checker_pytest/workers.py` (docstring only)
- `tests/conftest.py`, `tests/test_cpu_workers_sampling.py`,
  `tests/test_code_checker_pytest/test_workers_resolve.py`,
  `tests/test_code_checker_pylint/test_jobs.py`

## WHAT

```python
_PROC_STAT = Path("/proc/stat")

def _sampled_os() -> Literal["Windows", "Linux"] | None:  # replaces _is_windows
def _read_proc_stat() -> SystemTimes | None:              # new
```

Changed, same signatures: `_get_system_times`, `idle_fraction`,
`load_based_count`.

## HOW

- Import `read_file` from `mcp_tools_py.utils.file_utils`, not from
  `mcp_coder_utils`.
- `_get_system_times` gets an `elif sys.platform == "linux":` branch that returns
  `_read_proc_stat()`. Keep the `sys.platform` checks inline and keep the final
  `else` branch with its comment: mypy runs for Linux and win32 with
  `warn_unreachable`.
- `_read_proc_stat` has no platform check, so its tests also run on Windows.

## ALGORITHM

`_read_proc_stat`:

```
try: parts = first line of read_file(_PROC_STAT), split on whitespace
     if parts[:1] != ["cpu"]: return None
     fields = [int(x) for x in parts[1:9]]   # user..steal; guest* never included
except (OSError, ValueError): return None
if len(fields) < 7: return None              # softirq required, steal optional
return (fields[3] + fields[4], sum(fields), 0)   # idle+iowait, total, unused
```

`idle_fraction`: keep `None` for `d_total <= 0`, otherwise clamp
`Fraction(d_idle, d_total)` to 0–1.

`load_based_count`:

```
name = _sampled_os()
if name is None: return None, "auto, no CPU sampling on this OS"
sample idle and cpu_count; if either is None: return None, f"auto, {name}, CPU load unavailable"
return workers_for(logical, idle), f"auto, {name}, CPU load {load} %"
```

## DATA

- `SystemTimes` stays `tuple[int, int, int]` as `(idle, kernel, user)`, kernel
  including idle. Its docstring must say that the unit is 100 ns on Windows and
  clock ticks on Linux, where the total is in `kernel` and `user` is 0.
- `load_based_count() -> tuple[int | None, str]`, unchanged.

Update the docstrings in `cpu_workers.py` (module, `SystemTimes`,
`_get_system_times`, `load_based_count`) and `workers.py` (`_auto_count`) that
say Windows only.

## TESTS

`tests/conftest.py`:

- `_isolate_cpu_workers` patches `_sampled_os` to return `None` instead of
  `_is_windows`; `_get_system_times` stays patched.
- `windows` patches `_sampled_os` to return `"Windows"`.

`tests/test_cpu_workers_sampling.py` (no test reads the real load):

- `_read_proc_stat` with `_PROC_STAT` patched to a file in `tmp_path`,
  parametrized:
  - 10 fields: `guest` and `guest_nice` are not counted, `steal` counts as busy,
    `iowait` as idle
  - 7 fields (no `steal`): parsed
  - `None` for: missing file, empty file, first line not `cpu` (e.g. `cpu0 ...`),
    6 fields, a non-number
- `idle_fraction` clamps a backwards-stepping idle counter to 0 and an idle delta
  above the total delta to 1.
- `load_based_count` with `_sampled_os` patched to `"Linux"`, `os.cpu_count` to
  24 and `sample_idle` mocked, parametrized: idle (12 workers, load 0 %), busy
  (0 workers, load 92 %), failed (`None`, `CPU load unavailable`).
- `load_based_count` with the autouse default returns
  `(None, "auto, no CPU sampling on this OS")`.
- Linux only (`skipif`): the real `_get_system_times`, with `_PROC_STAT` patched
  to a fake file, returns the parsed tuple.
- Replace `test_real_is_windows_matches_platform`: the real `_sampled_os` returns
  `{"win32": "Windows", "linux": "Linux"}.get(sys.platform)`.
- `test_autouse_default_does_not_sample` asserts `_sampled_os() is None`.

`test_workers_resolve.py` and `test_jobs.py`: change `auto, not Windows` to
`auto, no CPU sampling on this OS`, and adjust the test names and class
docstrings that say "not Windows" or "on Windows only". No Linux cases per tool:
the sizing function is shared.

Slow or integration tests: none.
