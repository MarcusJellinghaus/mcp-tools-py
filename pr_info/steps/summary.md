# Summary: size `auto` workers by CPU load on Linux too (#381)

## Goal

On Linux, `auto` sizes pytest-xdist workers and pylint jobs from the sampled CPU
load, as on Windows. The formula, the pylint cap of 4 and the precedence of
explicit settings do not change.

## Architecture / design changes

All behaviour changes sit in `utils/cpu_workers.py`. Both tools already call
`load_based_count()`, so their code stays as it is.

- **Platform seam:** `_is_windows() -> bool` is replaced by
  `_sampled_os() -> Literal["Windows", "Linux"] | None`. It decides whether to
  sample and supplies the OS name on the `workers:` line. It stays the one
  function tests patch.
- **Second reading source:** `_read_proc_stat()` reads `/proc/stat` and returns
  the existing `SystemTimes` shape as `(idle, total, 0)`. `idle_fraction`
  divides by `kernel + user`, so the median and formula code is reused. No
  kernel/user split is needed on Linux.
- **Clamp:** `idle_fraction` limits the share to 0–1, because Linux counters can
  step back slightly.
- **No new module and no new dependency.**

## Behaviour

| Situation | Reason text on the `workers:` line | Count |
|---|---|---|
| Windows or Linux, sampled | `auto, <OS>, CPU load 48 %` | formula |
| Windows or Linux, sampling failed | `auto, <OS>, CPU load unavailable` | tool's default |
| macOS and others | `auto, no CPU sampling on this OS` | tool's default |

Fixed numbers, `"all"` and a pre-set `PYTEST_XDIST_AUTO_NUM_WORKERS` win as
before. The container CPU limit (`cpu.max`) is ignored.

## Files

No files or folders are created outside `pr_info/`.

| File | Step | Change |
|---|---|---|
| `src/mcp_tools_py/utils/cpu_workers.py` | 1 | seam, `/proc/stat` reader, clamp, docstrings |
| `src/mcp_tools_py/code_checker_pytest/workers.py` | 1 | docstring of `_auto_count` |
| `tests/conftest.py` | 1 | patch `_sampled_os` |
| `tests/test_cpu_workers_sampling.py` | 1 | reader, clamp, seam and Linux sizing tests |
| `tests/test_code_checker_pytest/test_workers_resolve.py` | 1 | new reason text |
| `tests/test_code_checker_pylint/test_jobs.py` | 1 | new reason text |
| `docs/user-config.md` | 2 | Linux sizing |
| `docs/python-best-practices/tools.md` | 2 | Linux sizing |
| `docs/architecture/architecture.md` | 2 | Linux sizing, new seam name |
| `docs/upgrade-notes.md` | 2 | new entry |

## Steps

1. [Linux CPU sampling with tests](step_1.md)
2. [Documentation](step_2.md)
