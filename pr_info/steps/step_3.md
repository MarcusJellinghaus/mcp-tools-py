# Step 3: Environment line (`log_environment`) wired into `main.main`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md`.
> Step 1 (`PythonEnvironment.source` / `via_path`) must already be in place.
> If `PythonEnvironment` has no `source` field, write one line to
> `pr_info/.blocked.txt` and stop.
> Follow TDD: write the tests first, then the implementation.  Run pylint,
> mypy, pytest (`markers=["not integration"]`), lint-imports and tach until
> all pass.  Run `tests/test_startup_time.py` with
> `extra_args=["-n", "0", "tests/test_startup_time.py"]` and
> `markers=["integration"]` to verify the startup budget.  Format the code and
> make exactly one commit.

## WHERE

- `src/mcp_tools_py/server.py`: new module-level functions
- `src/mcp_tools_py/main.py`: import and call `log_environment`
- `tests/test_server.py` (new; mirrors `server.py`)
- `tests/test_main_args.py`: `log_environment` patch in every `main()` call past `create_server`, and a call-order test
- `docs/architecture/architecture.md`: `main.py` and `server.py` entries

## WHAT (`server.py`)

```python
_VERSION_CODE = "import sys; print('.'.join(map(str, sys.version_info[:3])))"
_VERSION_TIMEOUT_SECONDS = 2

def _pyvenv_version(interpreter: Path) -> str | None: ...
def _python_version(interpreter: Path) -> tuple[str | None, str | None]: ...
def log_environment(context: ToolContext) -> None: ...
```

New imports in `server.py`: `platform`, `re`, `sys`;
`from mcp_tools_py.utils.project_config import resolve_test_paths`;
`from mcp_tools_py.utils.subprocess_runner import execute_command`.
Never import `subprocess` or `mcp_coder_utils` directly.

## HOW

- `main.py`: `from mcp_tools_py.server import create_server, log_environment`.
  Right after the `try/except FileNotFoundError` around `create_server`, call
  `log_environment(server.context)`, before `logger.info("Starting MCP server")`
  and `server.run()`.  Do not touch the `except` block or the
  `@log_function_call` on `create_server`.
- `ToolServer.__init__` is unchanged: no IO is added there.
- Keep `test_startup_time.py`'s docstring statement "no IO at boot" true.  The
  environment line runs after `create_server`.

## ALGORITHM

```
_pyvenv_version(interpreter):
    text = (interpreter.parent.parent / "pyvenv.cfg").read_text("utf-8")   # except (OSError, UnicodeDecodeError): return None
    for key in ("version_info", "version"):
        m = re.search(rf"^\s*{key}\s*=\s*(\d+\.\d+\.\d+)", text, re.MULTILINE)
        if m: return m.group(1)
    return None

_python_version(interpreter):
    if interpreter == Path(sys.executable): return platform.python_version(), "sys.executable"
    if version := _pyvenv_version(interpreter): return version, "pyvenv.cfg"
    result = execute_command([str(interpreter), "-I", "-c", _VERSION_CODE], timeout_seconds=_VERSION_TIMEOUT_SECONDS)
    out = result.stdout.strip()
    if result.return_code == 0 and re.fullmatch(r"\d+\.\d+\.\d+", out): return out, "subprocess"
    logger.warning("Could not determine the Python version of %s", interpreter); return None, None

log_environment(context):
    env, tool_env = context.environment, context.tool_environment
    version, version_source = _python_version(env.interpreter)
    tool_version, _ = _python_version(tool_env.interpreter)
    try: folders, note = resolve_test_paths(str(context.project_dir), context.test_folder)
    except (ValueError, OSError) as exc: logger.warning("Could not resolve the test folders: %s", exc); folders, note = None, None
    logger.info("Python environment", extra={...DATA below...})
```

`execute_command` reports a timeout or a launch failure as `return_code=1` with
empty stdout, so one check covers every failure.  `-I` stops project files from
shadowing modules and ignores `PYTHONHOME`/`PYTHONPATH`.  An interpreter that
only works with those variables ends up in the warning path, which is accepted.

## DATA

`extra=` of the `INFO` record `"Python environment"`.  All values are
JSON-friendly:

| key | value |
|-----|-------|
| `python_executable` | `str(env.interpreter)` |
| `python_source` | `env.source` |
| `python_via_path` | `env.via_path` |
| `python_version` | `"3.11.9"` or `None` |
| `python_version_source` | `"sys.executable"` / `"pyvenv.cfg"` / `"subprocess"` / `None` |
| `tool_env` | `str(tool_env.interpreter)` |
| `tool_python_version` | `str` or `None` |
| `test_folders` | `list[str]` or `None` |
| `test_folders_note` | `str` or `None` |

None of these keys collides with a `LogRecord` attribute.

## Tests (write first)

### `tests/test_server.py`

Build a real `ToolContext(project_dir=tmp_path, environment=..., tool_environment=PythonEnvironment(Path(sys.executable)))`.
Capture with `caplog.at_level(logging.INFO, logger="mcp_tools_py.server")`.
Patch `mcp_tools_py.server.execute_command` wherever no subprocess may run.

Version lookup:
- **Own interpreter:** `environment=PythonEnvironment(Path(sys.executable))` →
  `python_version == platform.python_version()`,
  `python_version_source == "sys.executable"`; `execute_command` is not called.
- **`pyvenv.cfg`, parametrized:** interpreter `tmp_path/"venv"/"Scripts"/"python.exe"`,
  and the file `tmp_path/"venv"/"pyvenv.cfg"`:
  - `version = 3.13.0` → `3.13.0`
  - `version_info = 3.11.9.final.0` → `3.11.9`
  - `version_info = 3.11.9` → `3.11.9`
  - both keys present, `version_info` wins

  In every case `source == "pyvenv.cfg"` and `execute_command` is not called.
- **Subprocess:** no `pyvenv.cfg`; the mock returns `CommandResult` with
  `return_code=0` and `stdout="3.12.4\n"` → `"3.12.4"`, `"subprocess"`.  Assert
  that the command is `[str(interp), "-I", "-c", ...]` and that
  `timeout_seconds == 2`.
- **Failure, parametrized:**
  - `return_code=1` with empty stdout (timeout or launch error)
  - `return_code=0` with `stdout="garbage"`

  Either way: a `WARNING` is logged, `python_version` and
  `python_version_source` are `None`, and `log_environment` returns normally
  (the server keeps starting).

Interpreter source (patch `mcp_tools_py.server.execute_command` and assert it
is not called; `p = tmp_path/"venv"/"Scripts"/"python.exe"` with
`tmp_path/"venv"/"pyvenv.cfg"` containing `version = 3.13.0`, the same layout
as the `pyvenv.cfg` tests, so no subprocess starts and no warning is logged):
- `environment=PythonEnvironment(p, source="--python-executable", via_path=True)`
  → `python_source == "--python-executable"`, `python_via_path is True`;
  `tool_env == str(Path(sys.executable))`;
  `tool_python_version == platform.python_version()`.
- `source="--venv-path"`, `via_path=False` → passed through unchanged.

Test folders:
- `test_folder="checks"` → `test_folders == ["checks"]`,
  `test_folders_note is None`.
- `testpaths = ["missing"]` in `pyproject.toml` → `["tests"]`, and the note is
  set.
- Invalid `pyproject.toml` (`"[tool.pytest\n"`, `test_folder=None`) → `WARNING`
  logged, both fields `None`, returns normally.
- `OSError`: patch `mcp_tools_py.server.resolve_test_paths` with
  `side_effect=OSError("denied")` → same outcome.

Field set: one test asserts the record has all nine keys in the DATA table.

### `tests/test_main_args.py`

- Patch `mcp_tools_py.main.log_environment` in every test that calls `main()`
  and gets past `create_server`.  That covers `_run_main` and the two step-2
  "default log file" / "explicit log file" tests that build their argv inline.
  Without the patch, the real `log_environment` runs on the `MagicMock` server
  context, and `_pyvenv_version` raises `TypeError` from `re.search` on a
  `MagicMock`.  `TestMissingInterpreter` exits before `log_environment` and
  needs no patch.
- New test: patch `create_server` (a `MagicMock` server) and `log_environment`.
  Give the patched `log_environment` a `side_effect` that asserts
  `server.run` has not been called yet.  After `main()`:
  - `log_environment` was called once with `server.context`
  - `server.run` was called once

## Docs (`docs/architecture/architecture.md`)

- `main.py` entry: "argument parsing, logging setup, the startup line with
  every parameter, server creation, the environment line".
- `server.py` entry: add one sentence.  `log_environment(context)` logs, once
  at startup and outside `ToolServer`, the resolved interpreters and how each
  was found, their Python versions (own interpreter → `pyvenv.cfg` → 2 s
  `-I` subprocess), and the test folders in effect.
