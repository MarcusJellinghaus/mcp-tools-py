# Summary: Log all startup parameters and the resolved environment at INFO (#313)

## Goal

At `INFO`, the server log must show the parameters the server was started with
and the Python environment the checks run in.  This makes it easy to spot a
mismatch, for example a client `env` block overriding `VIRTUAL_ENV` so that
pytest, mypy and pylint run in the wrong venv or Python version.

## Architectural / design changes

1. **`PythonEnvironment` records how its interpreter was found.**
   Two new dataclass fields, both with defaults and `compare=False`:
   - `source: str | None`: `"--venv-path"`, `"--python-executable"` or `"sys.executable"`.
   - `via_path: bool`: `True` when the `shutil.which` fallback found the interpreter.

   `resolve` sets both where the source is already known.  Its return type is
   unchanged.  Positional construction (`PythonEnvironment(path)`) and equality
   behave as before.  The module stays pure path work with no subprocess.

2. **The startup line holds every CLI parameter.**  In `main.main`, the
   `Starting MCP Tools Py server` record's `extra=` is
   `{**vars(args), "effective_project_dir": ..., "effective_log_file": ...}`.
   New CLI options are included automatically.  `project_dir` and `log_file` now
   hold the *raw* values; the effective values move to the `effective_*` keys.

3. **A new environment line, logged once at startup.**  `server.py` gains a
   public `log_environment(context: ToolContext) -> None`.  `main.main` calls it
   as `log_environment(server.context)` after `create_server` returns and before
   `server.run()`.  It is deliberately **not** called from `ToolServer.__init__`:
   - `ToolServer` construction stays IO-free.
   - Tests that build servers with dummy interpreters are unaffected.
   - `tests/test_startup_time.py` (import + `create_server`) is unaffected.

   It logs one `INFO` record with:
   - `python_executable`, `python_source`, `python_via_path`
   - `python_version`, `python_version_source`
   - `tool_env`, `tool_python_version`
   - `test_folders`, `test_folders_note`

4. **Version lookup, cheapest first** (private `_python_version` in `server.py`):
   1. `platform.python_version()` when the interpreter is the server's own
      `sys.executable`
   2. the venv's `pyvenv.cfg` (`version_info`, then `version`)
   3. `<python> -I -c "<print sys.version_info[:3]>"` through `execute_command`,
      with a 2 s timeout

   If all three fail, it logs a `WARNING` and both fields are `None`.  Startup
   never fails because of the environment line.  `get_environment_info` is
   intentionally not used: it has a 30 s timeout and a full distribution scan,
   and it caches failures.

5. **Test folders** come from `resolve_test_paths`.  A `ValueError` or `OSError`
   logs a `WARNING` and sets both test-folder fields to `None`.

No layering changes: `server` already depends on `utils` in both
`.importlinter` and `tach.toml`.

## Files

| File | Change |
|------|--------|
| `src/mcp_tools_py/utils/python_environment.py` | modify: `source`, `via_path` fields; set in `resolve` |
| `src/mcp_tools_py/main.py` | modify: startup line `extra=`; call `log_environment(server.context)` |
| `src/mcp_tools_py/server.py` | modify: add `log_environment`, `_python_version`, `_pyvenv_version` |
| `docs/architecture/architecture.md` | modify: `PythonEnvironment`, `main.py`, `server.py` entries |
| `tests/test_python_environment.py` | modify: tests for `source` / `via_path` |
| `tests/test_main_args.py` | modify: startup-line tests; every `main()` call past `create_server` patches `log_environment`; call-order test |
| `tests/test_server.py` | create: tests for `log_environment` and the version lookup (mirrors `server.py`) |

No new folders or modules besides the one test file.

## Steps

1. `step_1.md`: `PythonEnvironment.source` / `via_path`
2. `step_2.md`: startup line with every parameter and the `effective_*` keys
3. `step_3.md`: `log_environment` in `server.py`, wired into `main.main`

## Checks after every step

- `mcp__mcp-tools-py__run_pylint_check`
- `mcp__mcp-tools-py__run_mypy_check`
- `mcp__mcp-tools-py__run_pytest_check(markers=["not integration"])`
- `mcp__mcp-tools-py__run_format_code` before committing
