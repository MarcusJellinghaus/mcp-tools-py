# Step 2: Documentation

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_2.md`. Implement step 2
> only: update the documentation for the behaviour added in step 1. Check the
> wording against `src/mcp_tools_py/utils/cpu_workers.py`. Change no code.

## WHERE

- `docs/user-config.md`
- `docs/python-best-practices/tools.md`
- `docs/architecture/architecture.md`
- `docs/upgrade-notes.md`

## WHAT / HOW

Edit existing text; do not duplicate rows or sections per OS.

`docs/user-config.md`:

- Value tables of `pytest_workers` and `pylint_workers`: the column `Windows`
  becomes `Windows, Linux`.
- Resolution order step 4 and the sampling-failed bullet: Windows and Linux.
- Formula: the SMT explanation applies to both systems, not only Windows.
- Sampling paragraph: Windows uses `GetSystemTimes`; Linux uses the `cpu` line of
  `/proc/stat` (`iowait` counts as idle, `steal` as busy). In a Docker container
  that file normally shows the whole host. A container CPU limit (`cpu.max`) is
  not read.
- Reporting tables: rows read `auto`, Windows or Linux. State that the line names
  the OS and give one Linux example,
  `workers: 6 (auto, Linux, CPU load 48 %)`. The other-OS rows show
  `auto, no CPU sampling on this OS`.
- Timeouts: "a busy Windows machine" becomes "a busy Windows or Linux machine".

`docs/python-best-practices/tools.md`: both "on Windows" mentions of the dynamic
worker count become Windows and Linux.

`docs/architecture/architecture.md`:

- `code_checker_pytest` entry: sampling on Windows and Linux.
- `utils/cpu_workers.py` entry: add `/proc/stat` as the Linux source, and rename
  the seam `_is_windows` to `_sampled_os`.

`docs/upgrade-notes.md`: new entry at the top (older entries stay), titled for
#381, saying:

- On Linux, `auto` (the default) now sizes pytest's `-n auto` and pylint's
  `--jobs` (at most 4) by CPU load. This affects every Linux user.
- pylint was serial: it is now more parallel on a machine that is not busy.
- By the formula, 4 CPUs run serially at any load above 0 %, 8 CPUs above 50 %.
- Way back: `pytest_workers = "all"`, and `pylint_workers = 0` for serial pylint.
- Other systems are not sampled; their reason text is now
  `auto, no CPU sampling on this OS`.

## ALGORITHM / DATA

None.

## TESTS

None (documentation only). Slow or integration tests: none.
