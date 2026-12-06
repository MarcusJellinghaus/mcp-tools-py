# Step 2: Startup line with every parameter

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`.
> Follow TDD: write the tests first, then the implementation.  Run pylint,
> mypy and pytest (`markers=["not integration"]`) until all pass, format the
> code, and make exactly one commit.

## WHERE

- `src/mcp_tools_py/main.py` (`main`)
- `tests/test_main_args.py`

## WHAT

Only the `extra=` of the existing `logger.info("Starting MCP Tools Py server", ...)`
call in `main()` changes.  No new functions.

## HOW

Replace the current three-key dict with:

```python
extra={
    **vars(args),
    "effective_project_dir": str(project_dir),  # already .absolute(), not .resolve()
    "effective_log_file": log_file,             # computed default, given path, or None with --console-only
},
```

- `project_dir` and `log_file` now come from `vars(args)` as raw values.  This
  is intended (see the issue).
- Add a short comment above the call:
  - `vars(args)` keys go straight into the `LogRecord`, so an option named like
    a `LogRecord` attribute (`name`, `args`, `message`, …) would raise
    `KeyError`.
  - A parameter that ever carries a secret must be redacted here.

## DATA

The record carries every `argparse` dest as an attribute:
`project_dir`, `python_executable`, `venv_path`, `test_folder`,
`keep_temp_files`, `log_level`, `log_file`, `console_only`,
`refactoring_timeout`, `check_timeout`, `vulture_whitelist`.  It also carries
`effective_project_dir: str` and `effective_log_file: str | None`.  All values
are `str`, `bool`, `int` or `None`.

## Tests (write first) in `tests/test_main_args.py`

New class `TestStartupLine`.  Use `caplog.at_level(logging.INFO, logger="mcp_tools_py.main")`
and patch `mcp_tools_py.main.setup_logging` and `mcp_tools_py.main.create_server`
(the existing `_run_main` does both and passes `--console-only`).  Find the
record whose `getMessage() == "Starting MCP Tools Py server"`.

- **All parameters:** run `_run_main(tmp_path, "--test-folder", "checks")`.
  Compute `expected = vars(_build_parser().parse_args(argv[1:]))` from the same
  argv.  For every key, assert `getattr(record, key) == value`.  Assert
  `record.effective_project_dir == str(tmp_path.absolute())` and
  `record.effective_log_file is None`.
- **Default log file:** without `--console-only`, build argv inline with the
  same two patches:
  - `record.log_file is None`
  - `record.effective_log_file` lies under `tmp_path / "logs"` and matches
    `mcp_tools_py_*.log`
- **Explicit log file:** `--log-file <path>` → both `record.log_file` and
  `record.effective_log_file` equal that path.
