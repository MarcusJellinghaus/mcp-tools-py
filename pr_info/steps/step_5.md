# Step 5 — Documentation and upgrade note

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step
> (`pr_info/steps/step_5.md`) only. Document `pylint_workers` in
> `docs/user-config.md`, add an upgrade note, and update the architecture doc
> and docs index for `utils/cpu_workers.py` and `code_checker_pylint/jobs.py`.
> Docs only; no code changes. One commit.

## WHERE

- `docs/user-config.md`
- `docs/upgrade-notes.md`
- `docs/architecture/architecture.md`
- `docs/README.md`

## WHAT

`docs/user-config.md`:

- "Where" block: add `pylint_workers = "auto"   # "auto" | "all" | integer >= 0 (0 = serial)`;
  "read on every pytest run" → "read on every pytest and pylint run".
- New `## pylint_workers` section (after the pytest sections, before
  "Known limitations"), sharing the Formula/Sampling text by link rather than
  repeating it:
  - Value table (Windows / other OS): `"auto"` → formula capped at 4, serial
    below 2 → `--jobs=1` / no `--jobs` (pylint default, serial); `"all"` →
    `--jobs=0` (pylint counts the CPUs); integer `N` → `--jobs=max(N, 1)`,
    not capped. Note that pylint's own `--jobs 0` means *all CPUs*, the
    opposite of `pytest_workers = 0`; serial is never sent as `--jobs 0`.
  - Why the cap of 4: no measured gain above 4 workers; small targets pay
    ~2 s of worker startup.
  - Resolution order: `--jobs`/`-j` in `extra_args` (all spellings, incl.
    `--job=2`), then `jobs` in a `[tool.pylint.*]` table of `pyproject.toml`,
    then `pylint_workers`, then auto. The automatic `--jobs=N` goes before
    `extra_args`, so a caller's `--jobs` always wins.
  - Reporting: the note table from `summary.md`; placement in
    `run_pylint_check` (first line + blank line) and `check@*` (appended to
    pylint's summary).
  - Verify: `pylint_workers` item for `action` `None` and `"check"`.
  - Timeouts: the worker count never changes the limit; a serial run on a
    busy machine is slower — raise `pylint-timeout` (`check@*` already
    defaults to 600 s) or set `pylint_workers`.
- "Known limitations": add pylint items:
  - `jobs` in `.pylintrc`, `pylintrc`, `setup.cfg`, `tox.ini` or an
    `--rcfile` is not detected; the automatic `--jobs` then overrides it
    (set `pylint_workers` or pass `--jobs` in `extra_args`).
  - Requested, not actual, count: if multiprocessing is unavailable pylint
    falls back to one process (said only on stderr); the note shows the
    requested count.
- "Verify" and "Invalid values and files" sections: say they apply to both keys.

`docs/upgrade-notes.md` — new entry at the top:

```
## pylint runs in parallel on Windows, sized by CPU load (#333)
```

Content: on Windows, `run_pylint_check` and `check@full` now pass a
load-sized `--jobs` (up to 4) by default for every user; `pylint_workers = 0`
in `~/.mcp_coder/config.toml` restores serial runs. Every pylint reply gets a
`workers:` line (also on other OSes, where pylint stays serial by default).
An explicit `--jobs` in `extra_args` or `jobs` in `[tool.pylint.*]` of
`pyproject.toml` is left alone. New verify item `pylint_workers`. Link to
[User Configuration](user-config.md).

`docs/architecture/architecture.md`:

- Add a `utils/cpu_workers.py` bullet next to `utils/user_app_data.py`: CPU
  load sampling via kernel32 `GetSystemTimes`, the half-of-idle-CPUs formula,
  and the `[mcp_tools_py]` `*_workers` reader/verify, shared by pytest and
  pylint sizing; the single patch seam for tests.
- In the `code_checker_pytest` bullet, if it names `workers.py`, say the
  shared parts live in `utils/cpu_workers.py`; add a `code_checker_pylint`
  mention of `jobs.py` (resolves `--jobs`).

`docs/README.md`: User Configuration line →
"`[mcp_tools_py]` in `~/.mcp_coder/config.toml`: `pytest_workers` and
`pylint_workers`, how `-n auto` and pylint's `--jobs` are sized".

## Tests

None (docs only).
