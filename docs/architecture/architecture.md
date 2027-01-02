# MCP Tools Py Architecture Documentation

**Framework**: Arc42 Template | **Version**: 1.4 | **Last Updated**: 2026-12-28
**Maintainer**: Marcus Jellinghaus | **Review Frequency**: On major changes

---

## 1. Introduction & Goals

### System Purpose
MCP server providing automated code quality checking (pylint, pytest, mypy, deptry, ruff, bandit, vulture, tach, import-linter), code formatting (isort and black, or ruff) and Python refactoring tools (powered by jedi and rope) for Python projects, with LLM-optimized output designed for AI-assisted development workflows.

**Scope:** This server covers Python projects only. Support for other languages can be provided through separate, dedicated MCP servers with similar functionality.

Compared to a general-purpose bash MCP tool, this server offers a more controlled approach: only a defined set of tools can be executed, all operations are sandboxed within `project_dir`, output is size-limited to reduce context load (see [output-conventions.md](output-conventions.md)), and behavior is transparent via open source code and detailed structured logging.

### Key Features
- **Checker Integrations**: Nine checkers exposed as ten tools — pylint, pytest, mypy, deptry, ruff (check and fix), bandit, vulture, tach, import-linter — each formatting findings as an LLM-actionable prompt
- **Formatting**: isort and black, or ruff's import sort and `ruff format`, behind a single `run_format_code` tool that picks the formatter from `pyproject.toml`
- **Refactoring Tools**: Symbol listing, reference finding, symbol/module moving, and renaming via jedi and rope
- **Library Inspection**: `get_library_source` resolves a dotted import path to its source
- **LLM-Optimized Output**: Results formatted as actionable prompts for AI assistants
- **Subprocess Isolation**: STDIO isolation preventing MCP transport conflicts with Python subprocesses

### Quality Goals
- **Reliability**: Robust subprocess execution with timeout handling and error recovery
- **LLM Usability**: Output optimized for AI assistant comprehension and action
- **Cross-Platform**: Windows and Unix support with platform-specific process management
- **Extensibility**: Consistent checker module pattern enabling new tool integrations

### Stakeholders
- **AI Assistants**: Primary consumers — Claude Code, Claude Desktop, VSCode
- **Developers**: Configure and deploy the MCP server for their projects
- **MCP Coder**: Orchestration tool that uses this server for automated quality gates

---

## 2. Architecture Constraints

### Technical Constraints
- **Python 3.11+** minimum version
- **MCP Protocol** via STDIO transport, using `mcp` (FastMCP)
- **Subprocess Execution**: All tools run as separate processes
- **JSON Report**: Pytest results via `pytest-json-report` plugin
- **No git operations**: git belongs to `mcp-workspace`. The one exception is the untracked-file pre-check in `move_module` (`refactoring/rope_tools.py`): rope moves files with `git mv` inside git repos and ignores failures, so the check runs `git` directly to fail early.

### Dependencies

**Runtime**: `mcp[cli]`, `pylint`, `pytest` + `pytest-json-report` + `pytest-asyncio` + `pytest-xdist`, `mypy`, `deptry`, `ruff`, `bandit`, `vulture`, `tach`, `import-linter`, `black`, `isort`, `jedi`, `rope`, `pathspec`, `igittigitt`, `mcp-coder-utils` (brings `structlog` + `python-json-logger` for logging)

**Development**: `mcp-workspace`, `pydeps`

See `pyproject.toml` for version constraints.

### Conventions
- **Quality Gates**: mypy, ruff and pytest must pass after every change, run through the MCP tools (the changed modules' tests while working, the full fast (unit) suite once before finishing). pylint runs at the toolkit's `check@full` and in CI
- **MCP Tool Usage**: No direct bash commands for code quality (documented in `.claude/CLAUDE.md`)
- **Architecture Enforcement**: `tach.toml` and `.importlinter` enforce module boundaries
- **Formatting**: the `run_format_code` MCP tool before commits, which runs ruff's import sort and `ruff format` here because this repo declares `[tool.mcp-tools-py] formatter = "ruff"`

---

## 3. Context & Scope

```
┌─────────────────┐   STDIO/MCP   ┌──────────────────┐   subprocess    ┌─────────────────┐
│   MCP Client    │◄─────────────►│   mcp-tools-py   │────────────────►│ pylint  pytest  │
│                 │               │                  │                 │ mypy    ruff    │
│ • Claude Code   │               │  (MCP Server)    │                 │ bandit  vulture │
│ • Claude Desktop│               │  19 MCP tools:   │                 │ tach    black   │
│ • VSCode        │               │  10 checker +    │                 │ isort   deptry  │
│ • mcp-coder     │               │  1 formatter +   │                 │ lint-imports    │
│                 │               │  5 refactoring + │                 └─────────────────┘
│                 │               │  3 other         │   in-process    ┌─────────────────┐
└─────────────────┘               │                  │◄───────────────►│    jedi/rope    │
                                  └──────────────────┘                 │  (refactoring   │
                                           │                           │    library)     │
                                           ▼                           └─────────────────┘
                                   ┌──────────────┐
                                   │ Project Dir  │
                                   │ (target code │
                                   │  under test) │
                                   └──────────────┘
```

### Data Flow
1. MCP Client → Server: Tool invocation with parameters
2. Server → Subprocess: Command construction with STDIO isolation
3. Subprocess → Server: Raw output (stdout/stderr) and JSON reports
4. Server → Parsers → Reporting: Parsed into models, formatted into LLM prompts
5. Server → MCP Client: Formatted result string

---

## 4. Solution Strategy

### Key Strategies
- **Layered Architecture**: Strict dependency direction enforced by tach and import-linter
- **Consistent Checker Pattern**: Each checker package follows the same `models`/`parsers`/`reporting`/`runners` structure, using only the files its tool needs
- **Subprocess Isolation**: File-based STDIO redirection to prevent MCP transport conflicts
- **LLM Prompt Generation**: Results transformed into actionable prompts, not raw output
- **Bounded Output**: Every response is size-limited at the presentation layer, with counted cuts and drill-in hints — see [output-conventions.md](output-conventions.md)

### Architecture Patterns
- **Module Pattern**: Each checker is a self-contained package
- **Decorator Pattern**: `@log_function_call` for function call logging with timing

---

## 5. Building Block View

### Layer Architecture

```
┌─────────────────────────────────────────────────────┐
│  Entry Point Layer                                  │
│  ├── mcp_tools_py.__main__                          │
│  └── mcp_tools_py.main                              │
├─────────────────────────────────────────────────────┤
│  Server Layer                                       │
│  ├── mcp_tools_py.server                            │
│  └── Toolkit: toolkit, toolkit_pytest,              │
│      toolkit_checks, toolkit_summaries              │
├─────────────────────────────────────────────────────┤
│  Tool Implementation Layer                          │
│  ├── Registrars: checker_tools, formatter,          │
│  │   refactoring, utility_tools, inspect_library,   │
│  │   library_search                                 │
│  └── Checkers: code_checker_{pytest, pylint, mypy,  │
│      deptry, ruff, bandit, vulture, tach,           │
│      lint_imports}                                  │
├─────────────────────────────────────────────────────┤
│  Utilities Layer                                    │
│  ├── mcp_tools_py.utils                             │
│  └── mcp_tools_py.log_utils                         │
└─────────────────────────────────────────────────────┘
```

**Dependency Rules** (enforced by `tach.toml` and `.importlinter`):
- Each layer may only depend on layers below it
- `main` and `server` never import the toolkit (`server-toolkit-separation` contract); import-linter puts the toolkit below `server`, in the order `toolkit` → `toolkit_pytest` → `toolkit_checks` → `toolkit_summaries`, each importing only downward. tach keeps the toolkit in the server layer
- `checker_tools` depends on the `code_checker_*` packages, never the reverse; the other registrars (`formatter`, `refactoring`, `utility_tools`, `inspect_library`, `library_search`) depend on none of them
- Checker modules may NOT depend on each other
- `utils` may NOT depend on anything above it: the `code_checker_*` packages, the registrars (`checker_tools`, `formatter`, `refactoring`, `utility_tools`, `inspect_library`, `library_search`) or `server`
- `mcp_coder_utils` may only be imported by the six shim modules — `log_utils`, `utils/file_utils.py`, `utils/subprocess_runner.py`, `utils/user_app_data.py`, `utils/tool_wrapper.py` and `utils/text_limit.py` — and by `toolkit`, `toolkit_checks`, `toolkit_pytest` and `toolkit_summaries`, which import it directly and are exempted in `ignored_imports`; every other module imports it through the shims (`mcp_coder_utils_isolation` contract in `.importlinter`)
- `subprocess` may not be imported anywhere in `mcp_tools_py`; programs start through `utils/subprocess_runner.py` (`subprocess_isolation` contract in `.importlinter`)

### Checker Module Pattern

Each checker is a package following the same internal structure. Files are present only
when the tool needs them — `vulture` and `tach` keep their NamedTuple models in
`parsers.py` beside `reporting.py` and `runners.py`; `lint_imports` is `runners.py` alone.
Output size, grouping and drill-in hints follow
[output-conventions.md](output-conventions.md).

| File | Responsibility |
|------|---------------|
| `models.py` | Data classes for tool output (e.g., `PylintMessage`, `PytestReport`) |
| `parsers.py` | Parse raw tool output into model objects |
| `reporting.py` | Format parsed results into bounded, LLM-optimized prompts ([output-conventions.md](output-conventions.md)) |
| `runners.py` | Construct commands, execute subprocesses, orchestrate parse → report |
| `utils.py` | Module-specific helpers (optional; pytest and pylint only) |

Checkers are exposed by registrar modules, `checker_tools/<tool>_tool.py`, each holding a
single `register(mcp, checker_tools)` function. The nine checker packages have ten
registrar modules: `code_checker_ruff` backs two of them, `ruff_check_tool.py` and
`ruff_fix_tool.py`. `checker_tools` was a single module until #202 split it per tool.

### Module Overview

- **`main.py`** — CLI entry point: argument parsing (`argparse`), logging setup, the startup line with every parameter, server creation, the environment line
- **`__main__.py`** — `python -m mcp_tools_py`; calls `main.main`
- **`server.py`** — `ToolServer`: creates the FastMCP instance, wraps it in `GuardedMCP`, builds the one `ToolContext`, and delegates registration to six registrars that each take it — `CheckerTools`, `FormatterTools`, `RefactoringTools`, `UtilityTools`, `InspectTools`, `LibrarySearchTools`. Exposes 19 tools total (10 checker + 1 formatter + 5 refactoring + 1 utility + 1 inspection + 1 library search). `log_environment(context)` logs, once at startup and outside `ToolServer`, the resolved interpreters and how each was found, their Python versions (own interpreter → `pyvenv.cfg` → 2 s `-I` subprocess), and the test folders in effect
- **`toolkit*.py`** — the toolkit mcp-coder loads through the `mcp_coder.toolkits` entry point: `toolkit` (`PythonToolkit`: actions and verify), `toolkit_pytest` (the `test` action's pytest runs), `toolkit_checks` (the check action's other tool runners), `toolkit_summaries` (one-line error and timeout summaries); built on the `code_checker_*` packages, never imported by `server` or `main`
- **`checker_tools/`** — `CheckerTools`: registers the 10 checker MCP tools, one `<tool>_tool.py` module each
- **`formatter/`** — `FormatterTools`: registers `run_format_code`; `black_runner.py`, `isort_runner.py` and `ruff_runner.py` (`ruff_format`, `ruff_imports`) sequenced by `runner.py`, which also resolves the default steps; shared binary lookup, output and version helpers in `common.py`
- **`refactoring/`** — `RefactoringTools`: registers 5 refactoring MCP tools (`list_symbols`, `find_references`, `move_symbol`, `rename_symbol`, `move_module`) powered by jedi and rope. The rope operations run in a child process (`rope_cli.py`) that returns a typed status: `done` (carried out, or previewed), `refused` (validation stopped it before any file changed) or `failed` (rope raised or did not finish; files may have changed); `refused` and `failed` are MCP errors
- **`utility_tools.py`** — `UtilityTools`: registers `sleep`
- **`inspect_library.py`** — `InspectTools`: registers `get_library_source`, resolving a dotted import path to its source
- **`library_search.py`** — `LibrarySearchTools`: registers `search_library_files`, greping/globbing inside an installed package's source files anywhere in the project's configured Python environment, including the standard library
- **`code_checker_*`** — nine checker packages, one per external tool (pytest, pylint, mypy, deptry, ruff, bandit, vulture, tach, lint_imports), each following the Checker Module Pattern above
- **`code_checker_pytest`** — the most complex of them: JSON report parsing, `show_details` logic, `PytestRun` (`verdict.py`; the one typed result of a run — the verdict, pytest's exit code, the report or a `RunFailure` (`timeout`, `no_tests`, `error`), and the notes; `run_is_tool_error` decides from it whether the `run_pytest_check` reply is an MCP error), and the coverage digest (`coverage.py`: pytest-cov flags, coverage JSON, selection echo). `coverage_store.py` owns the saved coverage data of the last run, stored in `.mcp-tools-py/coverage/` in the target project. `coverage_run.py` owns one coverage run: `coverage_session` holds the temp folder, the coverage arguments, `fail_under`, start, report reading, finish and clean-up. `pytest_config.py` resolves the effective pytest config (the pytest table of `pyproject.toml` or `pytest.toml`, `PYTEST_ADDOPTS`, call overrides) and feeds the `addopts` line of the reply and the coverage selection; `marker_hint.py` adds the marker hint on the failure path. `report_data.py` extracts skip entries (pytest's folding, module-level skips), warning groups, duration entries and log records from the parsed report; `report_extras.py` renders what pytest's own report flags select (`-rs`, `-rw`, `--durations`, empty-result lines, the hint line, flag notes, the exit-5 skip block). `workers.py` sizes `-n auto` from `[mcp_tools_py] pytest_workers` in the user config (`~/.mcp_coder/config.toml`), sampling CPU load on Windows and Linux, and passes the count via `PYTEST_XDIST_AUTO_NUM_WORKERS`; it keeps only the pytest-specific parts (`-n` scope, presets, the env var), the shared sampling and config reading live in `utils/cpu_workers.py`
- **`code_checker_pylint`** — `jobs.py` resolves pylint's `--jobs` for `get_pylint_results`: an explicit `--jobs`/`-j` in `extra_args` or `jobs` in `[tool.pylint.*]` wins, else `[mcp_tools_py] pylint_workers`, else the load-based count from `utils/cpu_workers.py` capped at 4; it also renders the `workers:` note carried in `PylintResult.workers_note`
- **`utils/python_environment.py`** — `PythonEnvironment`: the target interpreter, where it came from (`source`: `--venv-path`, `--python-executable` or `sys.executable`; `via_path`: found by a PATH lookup), its script directory, and existence-checked console scripts. Equality uses only the interpreter. Pure path work, no subprocess
- **`utils/environment_info.py`** — `EnvironmentInfo` and the cached one-shot probe: Python version, `sys.path`, installed distributions, and which of the `python -m` tools import. Also `locate_packages`, which asks the target interpreter where named packages live and splits the answer into directories safe to put on `PYTHONPATH`, ones that are its own site-packages, and names it could not locate — uncached, because that answer can change while the server runs
- **`utils/target_scripts/probe.py`** — the script that probe runs, with four subcommands: `info` (the cached environment probe), `source` (library source for `get_library_source`), `locate` (where a package lives, for the lint-imports `PYTHONPATH` bridge) and `scope` (the directory a `search_library_files` scope names: the standard library for `stdlib`, otherwise a package's own directory). Executed under the *target* interpreter by absolute path and stdlib-only, so it works in an environment that has never heard of `mcp_tools_py` (enforced by the `target-scripts-stdlib-only` contract). Every run goes through `run_probe` in `environment_info.py`, which sets a fresh temporary working directory, so import-time side effects of probed libraries never land in the project; relative `PYTHONPATH` entries resolve against that temporary directory. Not interchangeable with `refactoring/rope_cli.py`, which runs under `sys.executable` with `-m` precisely because it must import `mcp_tools_py`
- **`utils/target_scripts/collect_markers.py`** — the one diagnostic collection of the toolkit's `test@unattended` and `verify("test")`: runs `pytest --collect-only` with the real run's arguments and writes each collected test's marker names as JSON, so `toolkit_pytest.diagnose_group` can say why an integration marker group selected no tests. Run by absolute path under the *target* interpreter with the project directory as cwd, like `probe.py`; imports only the standard library and pytest (the `target-scripts-stdlib-only` contract forbids `mcp_tools_py` imports)
- **`utils/tool_context.py`** — `ToolContext`: the single argument every registrar takes — project directory and both environments (`environment`, the configured project env used by pytest (with pytest-json-report), pylint, mypy and deptry; `tool_environment`, where mcp-tools-py runs, used by the seven console-script tools), plus the three questions a tool asks about its environment: is this tool there, is a distribution it needs (pytest-json-report, pytest-cov) installed, and what to say when it is not
- **`utils/mcp_protocols.py`** — `FastMCPProtocol`: the structural type of the server object a registrar registers against, so no tool module imports FastMCP; and `GuardedMCP`, which wraps `tool()` so every registered tool's string return passes through `guard_output` (outermost, above `@log_function_call`, so logs keep the full output). `GuardedMCP` registers each tool as an `async` wrapper that runs the sync tool in a worker thread (`asyncio.to_thread`), so a long call does not block other requests. Per-key `threading.Lock`s, taken inside the worker thread, serialise calls that share a key (`TOOL_LOCK_KEYS`: a tool's own name by default; groups `project-writes` and `jedi`; `get_library_source`, `search_library_files` and `sleep` unlocked). A call waiting more than `LOCK_WAIT_SECONDS` (10 s) fails with a busy error naming the running tool, and each locked tool's description gets a generated line saying so. Every tool is registered through the shared `wrap_tool(..., expected=(Exception,), max_error_chars=GUARD_CHARS)`: a `ToolFailure` (its message first bounded by `guard_output`) or any other exception reaches the client as `error_class`, which `server.py` passes in as FastMCP's `ToolError` (`GuardedMCP(mcp, error_class=ToolError)`), so `utils` needs no `mcp` import and the reply carries `isError: true` — see [output-conventions.md](output-conventions.md#errors-iserror)
- **`utils/tool_wrapper.py`** — thin re-export shim over mcp-coder-utils: `ToolFailure` (raised by a tool that could not deliver) and `wrap_tool`
- **`utils/text_limit.py`** — thin re-export shim over mcp-coder-utils: `bound_text`, the shared text bounding behind `utils/report_budget.py`
- **`utils/target_paths.py`** — `check_named_paths`: refuses paths the caller names (`target_directories`, and `coverage_source` with `coverage=True`, folders only) that are an empty list, an empty entry, or missing, by raising `ToolFailure`; run after the "tool installed" check
- **`utils/subprocess_runner.py`** — thin re-export shim over `mcp_coder_utils.subprocess_runner`: `execute_command()`, `CommandResult`, STDIO isolation for Python commands, cross-platform process termination
- **`utils/file_utils.py`** — thin re-export shim over `mcp_coder_utils.fs`: `read_file()` with encoding fallback
- **`utils/user_app_data.py`** — thin re-export shim over `mcp_coder_utils.user_app_data`: `get_user_app_data_dir()` (the `~/.mcp_coder` directory for `config.toml`)
- **`utils/cpu_workers.py`** — CPU load sampling via kernel32 `GetSystemTimes` (`ctypes`) on Windows and `/proc/stat` on Linux, the half-of-idle-logical-CPUs formula, and the `[mcp_tools_py]` `*_workers` reader and verify report (`read_workers_setting(key)`, `workers_verify(key)`), shared by pytest's `-n auto` and pylint's `--jobs` sizing. The single patch seam for tests: `_sampled_os`, `_get_system_times` and `_config_path` are only called here, so one autouse fixture isolates both
- **`utils/pytest_config_file.py`** — the pytest config locator: which file pytest reads (`pytest.toml` > `.pytest.toml` > `pytest.ini` / `.pytest.ini` > `pyproject.toml` > `tox.ini` / `setup.cfg`) and its pytest table, or a `problem` message when an INI file wins or `pyproject.toml` has both pytest tables. Shared by test-path resolution (`utils/project_config.py`) and `code_checker_pytest/pytest_config.py`, so test paths and `addopts` agree on the winning file; it lives in `utils` because import-linter forbids `utils` → `code_checker_pytest`
- **`utils/project_config.py`** — target-directory auto-detection (source folders from `pyproject.toml`, test folders from the pytest config's `testpaths` via `utils/pytest_config_file.py`, plus the `[tool.mcp-tools-py] script-directories` folders for the formatter, ruff, pylint and mypy), the pytest test-path resolver and `pytest_config_problem`, the source-only coverage lookup, plus subprocess timeout resolution from `[tool.mcp-tools-py]` (per-tool key, shared key, CLI value, built-in default). `_load_pyproject` reads the file for target-directory, test-path, coverage-source and timeout resolution, and backs `read_pyproject_tool_tables`, which returns the `[tool]` table to formatter resolution (the `[tool.mcp-tools-py] formatter` key), the pytest config reader (`code_checker_pytest/pytest_config.py`), pylint's `jobs` detection (`code_checker_pylint/jobs.py`) and the `ruff_imports` per-file-ignores notice
- **`utils/python_layout.py`** — the project's Python files as git lists them (`list_python_files`: tracked plus untracked not ignored, skipping dotted folders, venvs and deleted files) and the `target directories` verify report (`layout_verify`), returned as a `(status, message, hint)` tuple like `workers_verify`
- **`utils/line_length_config.py`** — `check_line_length_conflicts`, which reads `pyproject.toml` itself and warns the formatter when black, isort and ruff `line-length` settings differ
- **`utils/ruff_parsing.py`** — `RuffMessage` and `parse_ruff_json_output`, shared by `code_checker_ruff` and `formatter/ruff_runner.py`
- **`utils/report_counts.py`** — shared per-rule report helpers (directory split, total line, plural) for the ruff, pylint, bandit and mypy reports
- **`utils/report_budget.py`** — the shared output limits, `bound_text` (a thin wrapper of the shared `bound_text` from `utils/text_limit.py` with this repo's defaults), the global `guard_output`, and the `Location`/`render_locations`/`render_summary` renderers; see [output-conventions.md](output-conventions.md)
- **`log_utils.py`** — thin re-export shim over `mcp_coder_utils.log_utils`: `setup_logging()` (console/JSON file), `@log_function_call` decorator

---

## 6. Runtime View

### Tool Invocation (e.g., `run_pytest_check`)

```
MCP Client       pytest_tool.py            runners.py           subprocess_runner.py
    │                   │                      │                        │
    │  run_pytest_check │                      │                        │
    │──────────────────►│                      │                        │
    │                   │ coverage_session()   │                        │
    │                   │ (coverage runs only) │                        │
    │                   │  check_code_with_    │                        │
    │                   │  pytest()            │                        │
    │                   │─────────────────────►│                        │
    │                   │                      │  execute_command()     │
    │                   │                      │───────────────────────►│
    │                   │                      │                        │ [STDIO isolation]
    │                   │                      │   CommandResult        │
    │                   │                      │◄───────────────────────│
    │                   │                      │ parse + format         │
    │                   │  PytestRun           │                        │
    │                   │◄─────────────────────│                        │
    │                   │ build_pytest_reply() │                        │
    │                   │ CheckerTools._format_│                        │
    │                   │ pytest_result_with_  │                        │
    │                   │ details()            │                        │
    │  formatted string │                      │                        │
    │◄──────────────────│                      │                        │
```

All checker tools follow this same pattern, each entered through its own registrar module (`checker_tools/<tool>_tool.py`). Only pylint, pytest and mypy use the shared result formatters on `CheckerTools`; the other seven return a string their own package produced — from its `reporting.py`, or straight from `runners.py` for `lint_imports`, which has none. `GuardedMCP` passes every returned string through the global output guard. Pytest, bandit and deptry write a JSON report to a temporary file and parse that; the rest work from the command's stdout.

### STDIO Isolation (Python Subprocess)

When a Python command is detected (`is_python_command()`):
1. MCP-specific environment variables removed to prevent transport conflicts
2. Stdout/stderr redirected to temporary files instead of pipes
3. Process runs with `start_new_session=True` (Unix) for clean termination
4. Output read from files after completion; temp files cleaned up

---

## 7. Deployment View

See [README.md](../../README.md) for installation, CLI parameters, and MCP client configuration (Claude Desktop, VSCode, Claude Code).

- Installed into a virtual environment via `pip install` (end user) or `pip install -e ".[dev]"` (development)
- Runs as STDIO-based MCP server, launched by the MCP client
- Requires `--project-dir` pointing to the target codebase
- Optional: `--python-executable` to select the environment the tools work against (the deprecated `--venv-path` still resolves the interpreter from a venv). Two environments are in play, and the phrase "tool venv" has been used for both:
  - **project env** — holds the project's dependencies, and pytest, pytest-json-report, pylint, mypy and deptry. This is what the flags configure.
  - **tool env** — holds `mcp_tools_py` itself, launched by the MCP client. Not configurable through the flags.

  Only pytest, pylint, mypy and deptry need the configurable environment: the first three must import the project's dependencies in order to check them, and deptry reads the project env's installed distributions. pytest-json-report must sit in the same env, since pytest loads it as a plugin. The same interpreter therefore resolves library and symbol lookups. The console-script tools — black, isort, ruff, bandit, vulture, tach and lint-imports — only read source text, are mcp-tools-py's own dependencies and resolve in the tool env.

---

## 8. Cross-cutting Concepts

### Logging
- All modules use stdlib `logging.getLogger(__name__)` exclusively
- Structured fields passed via `extra={}` dict on stdlib log calls
- `log_utils.py` configures structlog internally for JSON file logging pipeline
- `@log_function_call` decorator captures parameters, timing, and results
- Default log location: `{project_dir}/logs/mcp_tools_py_{timestamp}.log`

### Name Resolution

> Any tool that resolves a Python name — module, symbol, or installed package — resolves
> it through `ToolContext.environment`. Never through the ambient process.

The one exception is `PythonToolkit._build_context`, which builds that environment from
`VIRTUAL_ENV` when it is set and non-empty (else `sys.executable`), because mcp-coder can
run from its own tool env. A `VIRTUAL_ENV` with no interpreter is an error, never a
fallback.

All six registrars take one `ToolContext`, which carries that environment; `UtilityTools`
accepts it without needing it, so the signature stays uniform. `get_library_source`
resolves the name in a child process under that interpreter, `search_library_files`
resolves its scope the same way, `list_symbols` and `find_references` hand it to jedi
as its `environment_path`, and the checkers run in it. Nothing resolves a project name
in the server's own process.

### Architecture Enforcement

See [dependencies/readme.md](dependencies/readme.md) for tool comparison, current contracts, and update guidelines.

| Tool | Config | Purpose |
|------|--------|---------|
| tach | `tach.toml` | Layer boundary enforcement |
| import-linter | `.importlinter` | Import contract validation |
| pylint `R0401` | `pyproject.toml` | Circular import detection (`cyclic-import`) |
| vulture | `vulture_whitelist.py` | Dead code detection |

`.importlinter` holds six contracts: the layer contract, which is exhaustive (every direct child module of `mcp_tools_py` must be in a layer), `server-toolkit-separation`, which keeps `main` and `server` free of imports from the four toolkit modules, a forbidden-imports contract keeping `utils` free of imports from the `code_checker_*` packages, the registrars (`checker_tools`, `formatter`, `refactoring`, `utility_tools`, `inspect_library`, `library_search`) and `server`, `mcp_coder_utils_isolation`, which confines `mcp_coder_utils` imports to the six shim modules (`log_utils`, `utils/file_utils.py`, `utils/subprocess_runner.py`, `utils/user_app_data.py`, `utils/tool_wrapper.py`, `utils/text_limit.py`), `target-scripts-stdlib-only`, which keeps `utils/target_scripts/` free of every project import, and `subprocess_isolation`, which lets only `utils/subprocess_runner.py` (via mcp-coder-utils) start programs: no module in `mcp_tools_py` imports `subprocess`. The `ignored_imports` of `mcp_coder_utils_isolation` exempt the six shims plus `toolkit`, `toolkit_checks`, `toolkit_pytest` and `toolkit_summaries`, which import `mcp_coder_utils` directly. tach's `root_module = "allow"` makes tach fail on a module without an entry in `tach.toml`.

### CI Pipeline

`.github/workflows/ci.yml`, laid out as in mcp_coder:
- **push-checks** (every push, not again on the PR): ruff-format, ruff, mypy (twice: Linux and --platform win32), file-size, no-url-deps, import-linter, vulture, pylint (configured in `pyproject.toml`, incl. `R0401`; `--jobs 0`)
- **pr-checks** (PR, main push, dispatch): tach, deptry
- **unit-tests** and **integration-tests** (push and PR): pytest with `--cov`; unit-tests also runs the startup-budget test alone (`-n 0`)
- **unit-tests-windows** and **unit-tests-py314** (PR, main push, dispatch; skipped with lowest-deps): unit tests on Windows/3.11 and Linux/3.14, no coverage
- **coverage** (PR and main push): combines both runs, diff-cover on PRs, badge on main. Reporting only, never a gate
- **check-forbidden-folders** (PR only): `pr_info/`, `.scratch/` and the manual-test sample project
