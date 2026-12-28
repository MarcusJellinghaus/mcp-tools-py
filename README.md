# MCP Tools Py

[![CI](https://github.com/MarcusJellinghaus/mcp-tools-py/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/MarcusJellinghaus/mcp-tools-py/actions/workflows/ci.yml) [![PyPI](https://img.shields.io/pypi/v/mcp-tools-py)](https://pypi.org/project/mcp-tools-py/) [![Python](https://img.shields.io/python/required-version-toml?tomlFilePath=https://raw.githubusercontent.com/MarcusJellinghaus/mcp-tools-py/main/pyproject.toml)](https://pypi.org/project/mcp-tools-py/) [![License](https://img.shields.io/github/license/MarcusJellinghaus/mcp-tools-py)](LICENSE)

[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff) [![mypy](https://img.shields.io/badge/mypy-strict-blue)](https://mypy.readthedocs.io/) [![pylint](https://img.shields.io/badge/linting-pylint-yellowgreen)](https://github.com/pylint-dev/pylint) [![architecture](https://img.shields.io/badge/architecture-enforced-blue)](docs/architecture/architecture.md#architecture-enforcement) [![coverage](https://img.shields.io/endpoint?url=https://gist.githubusercontent.com/MarcusJellinghaus/9a7892066964f11765a07d74285ad104/raw/mcp-tools-py-coverage.json)](https://github.com/MarcusJellinghaus/mcp-tools-py/actions/workflows/ci.yml) [![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/MarcusJellinghaus/mcp-tools-py/badge)](https://scorecard.dev/viewer/?uri=github.com/MarcusJellinghaus/mcp-tools-py) [![CodeQL](https://github.com/MarcusJellinghaus/mcp-tools-py/actions/workflows/github-code-scanning/codeql/badge.svg)](https://github.com/MarcusJellinghaus/mcp-tools-py/actions/workflows/github-code-scanning/codeql)

A Model Context Protocol (MCP) server providing code quality checking operations with easy client configuration. This server offers an API for performing code quality checks within a specified project directory, following the MCP protocol design.

## Overview

This MCP server enables AI assistants like Claude (via Claude Desktop), VSCode with GitHub Copilot, or other MCP-compatible clients to run code quality checks, formatting and refactoring on Python projects. See [Available Tools](#available-tools) for the full list.

**Scope:** This server covers Python projects only. Support for other languages can be provided through separate, dedicated MCP servers with similar functionality.

**New to these checks?** [Python Best Practices for Development with LLMs](docs/python-best-practices/README.md) explains which ones to use, why, and when to run them.

**Why a dedicated MCP server instead of bash access?**

A general-purpose bash MCP tool allows more flexibility, but at the expense of less control. This server takes a more focused approach:

- **Security**: Only a defined set of tools can be executed — see [Available Tools](#available-tools). All operations are scoped to the specified `project_dir`.
- **Context management**: Results are formatted and size-limited to reduce context load on the AI assistant. Output is structured as actionable prompts rather than raw tool output.
- **Transparency**: The server is open source, and detailed structured logging records every tool call with parameters, timing, and results.

## Features

All tools are listed under [Available Tools](#available-tools). The sections below
document the parameters of the most-used ones.

### Pylint Parameters

The pylint tools expose the following parameters for customization:

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `extra_args` | list | None | Optional list of additional pylint CLI arguments (e.g. `["--disable=W0611"]`) |
| `target_directories` | list | None (auto-detected) | Directories to analyze relative to project_dir. Auto-detected from `pyproject.toml` when omitted, incl. `script-directories` |
| `max_issues` | integer | 1 | Number of issue types shown in detail; the rest are summarised as counts. `0` = counts only (per-rule count and directory split) |

### Pylint Configuration

Pylint reads your project's `pyproject.toml` automatically. Control which issues
are reported by configuring `[tool.pylint.messages_control]` in your `pyproject.toml`.
See [docs/pyproject-configuration.md](docs/pyproject-configuration.md) for examples
and migration guidance.

### Target Directory Auto-Detection

When `target_directories` is not specified, the tools that accept it (pylint, mypy, ruff
check, ruff fix, bandit, vulture, and `run_format_code`) auto-detect directories from
`pyproject.toml` and the pytest config:

- **Source dirs** from `[tool.setuptools.packages.find] where` (fallback: `["src"]`)
- **Test dirs** from the pytest config's `testpaths` (`pyproject.toml` or `pytest.toml`; fallback: `["tests"]`)
- **Script dirs** from `[tool.mcp-tools-py] script-directories` (formatter, ruff check,
  ruff fix, pylint and mypy only; not vulture or bandit). See
  [docs/pyproject-configuration.md](docs/pyproject-configuration.md#toolmcp-tools-py-script-directories--extra-code-folders)

mypy and bandit drop folders already covered by another one (e.g. `tests` under `.`).

`run_deptry_check` auto-detects source directories only, excluding test paths.

Only source and test directories that actually exist on disk are included. If none
of the resolved directories exist, an error is returned; existing script folders
alone are enough to avoid it. A `script-directories` entry whose folder does not
exist is an error, not skipped. You can override auto-detection by passing an
explicit list:

- `["src"]` - Analyze only source code directory
- `["src", "tests"]` - Analyze both source and test directories
- `["mypackage", "tests"]` - For projects with different package structures
- `["."]` - Analyze entire project directory (may be slow for large projects)

### Pytest Parameters

`run_pytest_check` exposes the following parameters for customization:

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `markers` | list | None | Optional list of pytest markers to filter tests. Entries are joined with `and`; the result replaces an `-m` from the project's `addopts` as a whole expression, it is not added to it. Check the markers the project registers (`markers` in `[tool.pytest.ini_options]` / `[tool.pytest]` in `pyproject.toml`, or `[pytest]` in `pytest.toml`) before using `-m`; a wrong name is reported when the run fails. Skip integration tests the current task doesn't affect, e.g. `markers=["not integration"]` |
| `extra_args` | list | None | Optional list of additional pytest arguments; use `-v`/`-vv`/`-vvv` to control verbosity. The project's `addopts` apply first (e.g. `-n auto`), so don't add them again; `extra_args=["-o", "addopts="]` runs without them. A later `-m` here replaces the `addopts` `-m`. By default the reply shows counts (incl. `⚠️ Warnings: N`) and at most one hint line; pytest's own flags add detail: `--durations=N`, `-rs` (skip reasons), `-rw` (warnings), `-ra`/`-rA` (both), `--show-capture=no\|stdout\|stderr\|log\|all` (failing-test blocks), `-s` (passing tests' stdout, stderr and logs). `--snapshot-update` adds a note to check `git status` |
| `env_vars` | dictionary | None | Optional environment variables for the subprocess. `PYTEST_ADDOPTS` from the environment also applies; `env_vars={"PYTEST_ADDOPTS": ""}` clears it (`-o addopts=` does not) |
| `timeout_seconds` | integer | None (resolved from config, else 300) | Maximum seconds to wait for the test run. Positive integers only |
| `coverage` | boolean | False | Measure coverage with pytest-cov and append a coverage digest to the reply |
| `coverage_source` | list | None (auto-detected) | Directories to measure. Auto-detected from `[tool.setuptools.packages.find] where`, excluding test paths |
| `max_modules` | integer | 10 | How many modules the coverage digest's gap ranking details; `0` shows only the overview |
| `use_last_coverage_run` | boolean | False | Run no tests and return the digest of the last coverage run. Only `coverage_source` (to narrow it) and `max_modules` can be combined with it |
| `combine_with_previous` | boolean | False | Merge this coverage run with the saved runs. Requires `coverage=True` |

**Note:** The tool never adds `-n`. Tests run in parallel only when you pass `-n` or the project's `addopts` sets it. `-n 0` disables pytest-xdist. The worker count of `-n auto` follows `[mcp_tools_py] pytest_workers` in `~/.mcp_coder/config.toml` ([docs/user-config.md](docs/user-config.md)); `-n auto` in `extra_args` does not bypass it, a numeric `-n N` does.

**Run outcomes:** Only a verified pass reads "Pytest check completed." Test failures show the failure details. The reply starts with the counts, plus `N of M selected tests did not run` when a stop option such as `-x` or `--maxfail` left tests unrun. A run that errored, including a non-zero exit with no failing tests or an xdist collection mismatch, reads "Pytest run reported an error." with the problems, plus the exit code unless collection failures explain it and no test failed. A `--collect-only` run reads "Collected N tests ... No tests were run." followed by the selected test IDs, one per line, capped at 300 lines. Any other run that collected tests but reported no outcomes reads "Collected N tests but none reported an outcome. Not verified."

**Coverage:** `coverage=True` needs `pytest-cov` installed in the project's environment. The digest gives the total, a per-package table, the modules with the most missing statements and their per-function line ranges, the modules with nothing covered, and the test selection the numbers come from. The project's `fail_under` is reported but not applied, so pass/fail reflects the tests only. To exclude code, use coverage's own `[tool.coverage.run] omit` or `# pragma: no cover`. Coverage doesn't trace subprocesses by default; a project can enable it with `[tool.coverage.run] patch = ["subprocess"]`, which needs coverage 7.10 or later.

**Reusing the last run:** Each coverage run saves its data in `.mcp-tools-py/coverage/` in the project; the directory ignores itself, so the project needs no `.gitignore` entry. `use_last_coverage_run=True` then returns that run's digest without running tests, repeating its selection line and warnings. `coverage_source` narrows the digest to directories below what was measured, and anything else is refused. Any edited, new or deleted `.py` file in the source, explicit `coverage_source` or test directories returns `stale — rerun`, with no numbers. Limits of that check: config changes aren't detected, and a root `conftest.py`, path arguments outside the test directories and package-name sources are outside its scope.

**Combining partial runs:** Merging is opt-in: a plain coverage run replaces the saved data, so its numbers mean exactly that run. `combine_with_previous=True` merges the new run with the saved runs, so code exercised only by another selection counts as covered. The selection line lists every merged selection, the warning lines add up the counts of every merged run, and `use_last_coverage_run=True` returns the merged set. A rerun of an identical selection replaces its earlier data. Selections differ by their markers, `-k`, paths, other arguments and `env_vars`, regardless of order. Saved runs are discarded, keeping only the new run and saying so in the reply, when `coverage_source` changed, a `.py` file in scope changed since the saved runs or during this run, or the merge failed, such as after a change of the branch setting. A run with no report leaves the saved runs unchanged and says so. The first run with no saved data behaves like a plain run. The toolkit's `full` depth never merges; it always replaces the saved data.

### Mypy Parameters

The mypy tools expose the following parameters for customization:

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `disable_error_codes` | list | None | List of mypy error codes to ignore |
| `target_directories` | list | None (auto-detected) | Directories to check relative to project_dir. Auto-detected from `pyproject.toml` when omitted, incl. `script-directories` |
| `follow_imports` | string | None (no flag sent; the project's `[tool.mypy]` decides) | How to handle imports during type checking |
| `cache_dir` | string | None (no flag sent; `MYPY_CACHE_DIR` decides, else `[tool.mypy] cache_dir`, else `.mypy_cache`) | Custom cache directory for incremental checking |
| `timeout_seconds` | integer | None (resolved from config, else 120) | Maximum seconds to wait for mypy. Positive integers only |
| `max_issues` | integer | 3 | Number of error codes shown in detail (10 location rows each); the rest get one summary line each. `0` = counts only (per-code count and directory split). When mypy exits with code 2, the code holding the last error is also shown in detail without counting against `max_issues`, including with `max_issues=0` |

### Mypy Configuration

Mypy reads your project's `pyproject.toml` automatically, and `[tool.mypy]` is the
single source of truth for the flag set — the tool adds only output-formatting flags,
unless you pass `follow_imports`, `cache_dir` or `disable_error_codes`. A project with
no `[tool.mypy]` section of its own has no floor: with no config in scope it runs at
mypy's defaults and reports "passed" having checked very little; with a parent
directory's config (mypy 1.15 and later) or a user-level `~/.config/mypy/config` or
`~/.mypy.ini` in scope it runs at those settings and can report errors the project
never asked for. See
[docs/pyproject-configuration.md](docs/pyproject-configuration.md) for migration
guidance and the effect on mypy's cache.

## Command Line Interface (CLI)

### Basic Usage

```bash
mcp-tools-py --project-dir /path/to/project [options]
```

### Required Parameters

| Parameter | Type | Description |
|-----------|------|-------------|
| `--project-dir` | string | **Required**. Base directory for code checking operations |

### Optional Parameters

#### Python Configuration
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `--python-executable` | string | sys.executable | Path to the Python interpreter of the project's environment. pytest, pylint, mypy and deptry run in it and library/symbol lookups resolve against it, so it must be the environment holding the project's dependencies, with deptry and pytest-json-report installed. black, isort, ruff, bandit, vulture, tach and lint-imports come from mcp-tools-py's own environment and need not be installed here. A bare name is looked up on PATH; a path that neither exists nor resolves fails at startup |
| `--venv-path` | string | None | **Deprecated**, hidden from `--help`. Still accepted, and still resolves the interpreter (taking precedence over `--python-executable`), but no longer used to locate tools. Use `--python-executable` instead |

#### Test Configuration
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `--test-folder` | string | None | Path to the test folder (relative to project-dir). Overrides `testpaths`. Defaults to the pytest config's `testpaths` (`pyproject.toml` or `pytest.toml`), then `tests` |
| `--keep-temp-files` | flag | False | Keep temporary files after test execution. Useful for debugging when tests fail |

#### Logging Configuration
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `--log-level` | string | "INFO" | Set logging level. Choices: DEBUG, INFO, WARNING, ERROR, CRITICAL |
| `--log-file` | string | None | Path for structured JSON logs. If not specified, logs go to `project_dir/logs/mcp_tools_py_{timestamp}.log` |
| `--console-only` | flag | False | Log only to console: no default log file, and `--log-file` is ignored |

#### Tool Configuration
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `--check-timeout` | integer | None (120; pytest 300) | Timeout in seconds for every checker and formatter subprocess. Overridden per tool by `[tool.mcp-tools-py]` in the project's `pyproject.toml` — see [Project configuration](docs/pyproject-configuration.md) |
| `--refactoring-timeout` | integer | 120 | Timeout in seconds for rope refactoring operations |
| `--vulture-whitelist` | string | "vulture_whitelist.py" | Path to the vulture whitelist file, relative to project-dir. Auto-included by `run_vulture_check` when the file exists |

### Notes

- When the deprecated `--venv-path` is specified, it takes precedence over `--python-executable`. Resolving the interpreter is now its only effect
- The `--console-only` flag is useful during development to avoid creating log files
- Log files are created in JSON format for structured analysis
- Temporary files are automatically cleaned up unless `--keep-temp-files` is specified

## Environment Configuration

Two environments are in play, and only one of them is configurable:

- **project env** — named by `--python-executable`. It holds your project's dependencies, and pytest (with pytest-json-report), pylint, mypy and deptry, which have to import or inspect those dependencies to do their work. pytest-json-report is a runtime dependency of mcp-tools-py, so it is present when mcp-tools-py is installed into the project env; installing mcp-tools-py in its own environment does not put it into the project's environment. Library and symbol resolution (`get_library_source`, `list_symbols`, `find_references`) follows the same interpreter, so pointing the flag at the wrong venv makes those tools resolve against the wrong packages. Library lookups run in a throwaway working directory, so files a library writes on import don't land in your project, and relative `PYTHONPATH` entries are not resolved against the project.
- **tool env** — where `mcp_tools_py` itself is installed. It supplies black, isort, ruff, bandit, vulture, tach and lint-imports, which are mcp-tools-py's own dependencies. It is **not** configurable. It must be a virtual environment; see [Installation](#installation).

Those seven therefore run at the tool env's versions, which may differ from what your project pins, so a project that cares about parity with its CI should keep compatible ranges in both places. lint-imports still checks your working tree: it runs from the tool env, but finds the project's root package, read from the import-linter config and located through the project interpreter. A custom `contract_types` entry inside that root package still resolves through the same bridge; one that lives in a separate distribution installed only in the project env does not, since only the root package's directory is handed over.

The first example below builds that path by interpolating an environment variable, so an unset or stale variable leaves `--python-executable` pointing nowhere. The server then fails at startup with a `FileNotFoundError` naming the flag, rather than starting up and reporting the project's tools as missing. A bare interpreter name such as `python3` is looked up on PATH instead.

### Correct Configuration

Point to the project's venv, with pytest, pytest-json-report, pylint, mypy and deptry installed in it, here on Windows:

```json
{
    "mcpServers": {
        "mcp-tools-py": {
            "command": "mcp-tools-py",
            "args": [
                "--project-dir", "/path/to/your/project",
                "--python-executable", "${VIRTUAL_ENV}\\Scripts\\python.exe"
            ]
        }
    }
}
```

On macOS and Linux the interpreter sits in `bin` instead:

```text
                "--python-executable", "${VIRTUAL_ENV}/bin/python"
```

### Incorrect Configuration

Do **not** point to an interpreter that is not the project's:

```json
{
    "mcpServers": {
        "mcp-tools-py": {
            "command": "mcp-tools-py",
            "args": [
                "--project-dir", "/path/to/your/project",
                "--python-executable", "/usr/bin/python3"
            ]
        }
    }
}
```

A system interpreter, or any venv that is not the project's, reports pytest, pytest-json-report, pylint, mypy and deptry as missing and resolves library and symbol lookups against the wrong packages. Your project's own `.venv` fails the same way if those five are not installed in it — install them there rather than pointing the flag elsewhere.

### Troubleshooting

- **"Python interpreter not found"** at startup: `--python-executable` points at a path that doesn't exist — usually because the environment variable it interpolates is unset. The message names the flag that supplied the path.
- **"No module named pytest"** (or pylint/mypy/deptry), or **"pytest-json-report is not available"**: Your `--python-executable` points to an environment that doesn't have the required tools installed. Point it at the project's environment and install them there.
- **"ruff is not available"** (or black/isort/bandit/vulture/tach/lint-imports): these console scripts come from the tool env, not from `--python-executable`, so the flag is not the problem. They are dependencies of mcp-tools-py, and the message names the tool env directory searched: reinstall mcp-tools-py with its dependencies and restart the server. If mcp-tools-py was installed outside a virtual environment, redo the install inside one.
- **After installing missing tools**: pytest, pylint, mypy, deptry, pytest-json-report and pytest-cov are answered by a probe of the configured interpreter that runs once and is cached for the process lifetime, so a refusal persists until the MCP server restarts — restart it after installing any of them.

## Installation

**Install mcp-tools-py in a virtual environment** (venv, virtualenv or uv). Its console-script tools are looked up only next to the interpreter it runs on, so installs that put scripts elsewhere are not supported: `pip install --user`, global installs on Windows, conda on Windows. This applies to mcp-tools-py's own environment. `--python-executable` names your project's environment separately.

MCP clients do not activate a virtual environment. In client configs, set `command` to the script's full path (`<venv>\Scripts\mcp-tools-py.exe` on Windows, `<venv>/bin/mcp-tools-py` elsewhere). Pass `--python-executable` unless mcp-tools-py is installed in the project's own environment.

See [INSTALL.md](INSTALL.md) for detailed installation instructions.

**Quick install:**

```bash
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install from GitHub (recommended)
pip install git+https://github.com/MarcusJellinghaus/mcp-tools-py.git

# Verify installation
mcp-tools-py --help
```

**Development install:**

```bash
# Clone and install for development
git clone https://github.com/MarcusJellinghaus/mcp-tools-py.git
cd mcp-tools-py
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install -e ".[dev]"
mcp-tools-py --help
```

## MCP Client Configuration

This server can be configured with [mcp-config](https://github.com/MarcusJellinghaus/mcp-config), a separate Python tool you install yourself — it is not a dependency of this package. It provides:

- **Interactive setup**: Works with Claude Desktop and VSCode
- **Configuration management**: Add, remove, and view server configurations
- **Server repository**: Access to curated MCP server collection

**Prerequisites:** Install Python, then install mcp-config separately.

**Note:** While other MCP clients like Windsurf and Cursor support MCP servers, they may require manual configuration.

## Using as a Dependency

### In requirements.txt

Add this line to your `requirements.txt`:

```txt
mcp-tools-py @ git+https://github.com/MarcusJellinghaus/mcp-tools-py.git
```

### In pyproject.toml

Add to your project dependencies:

```toml
[project]
dependencies = [
    "mcp-tools-py @ git+https://github.com/MarcusJellinghaus/mcp-tools-py.git",
    # ... other dependencies
]

# Or as an optional dependency
[project.optional-dependencies]
dev = [
    "mcp-tools-py @ git+https://github.com/MarcusJellinghaus/mcp-tools-py.git",
]
```

### Installation Commands

After adding to requirements.txt or pyproject.toml:

```bash
# Install from requirements.txt
pip install -r requirements.txt

# Install from pyproject.toml
pip install .
# Or with optional dependencies
pip install ".[dev]"
```

## Running the Server

### Using the CLI Command (Recommended)
After installation, you can run the server using the `mcp-tools-py` command:

```bash
mcp-tools-py --project-dir /path/to/project [options]
```

### Using Python Module (Alternative)
You can also run the server as a Python module:

```bash
python -m mcp_tools_py --project-dir /path/to/project [options]

# Or for development (from source directory)
python -m src.main --project-dir /path/to/project [options]
```

For detailed information about all available command-line options, see the [CLI section](#command-line-interface-cli).

## Project Structure Support

The server automatically detects and analyzes Python code in standard project structures:

**Default Analysis:**
- `src/` directory (if present) - Main source code
- `tests/` directory (if present) - Test files

**Custom Project Structures:**
Use the `target_directories` parameter to specify different directories:

```python
# For a package-based structure
target_directories = ["mypackage", "tests"]

# For a simple project with code in root
target_directories = ["."]

# For complex multi-module projects
target_directories = ["module1", "module2", "shared", "tests"]
```

## Structured Logging

The server provides comprehensive logging capabilities:

- **Standard human-readable logs** to console for development/debugging
- **Structured JSON logs** to file for analysis and monitoring
- **Function call tracking** with parameters, timing, and results
- **Automatic error context capture** with full stack traces
- **Configurable log levels** (DEBUG, INFO, WARNING, ERROR, CRITICAL)
- **Default timestamped log files** in `project_dir/logs/mcp_tools_py_{timestamp}.log`

Example structured log entries:
```json
{
  "timestamp": "2025-08-05 14:30:15",
  "level": "info",
  "event": "Starting pylint check",
  "project_dir": "/path/to/project",
  "target_directories": ["src", "tests"],
  "max_issues": 1
}
```

Use `--console-only` to disable file logging for simple development scenarios.

## Quick MCP Client Setup

### Automated Setup (Recommended)

1. **First install the server:**
   ```bash
   python -m venv .venv
   source .venv/bin/activate  # On Windows: .venv\Scripts\activate
   pip install git+https://github.com/MarcusJellinghaus/mcp-tools-py.git
   ```

2. **Configure with [mcp-config](https://github.com/MarcusJellinghaus/mcp-config)** (install it separately — it is not pulled in by this package):
   ```bash
   mcp-config
   ```
   Then select "Add New" and search for this server.

This will prompt you for your project directory and automatically configure your MCP client.

**Note:** mcp-config's server registry does not yet carry an entry for `mcp-tools-py`, so use the Manual Setup below if it cannot find this server.

### Manual Setup

If you prefer manual configuration, edit your MCP configuration file:

**Claude Desktop** (`%APPDATA%\Claude\claude_desktop_config.json` on Windows):
```json
{
    "mcpServers": {
        "mcp-tools-py": {
            "command": "mcp-tools-py",
            "args": ["--project-dir", "/path/to/your/project"]
        }
    }
}
```

**For development mode:**
```json
{
    "mcpServers": {
        "mcp-tools-py": {
            "command": "python",
            "args": [
                "-m",
                "src.main",
                "--project-dir",
                "/path/to/your/project"
            ],
            "env": {
                "PYTHONPATH": "/path/to/mcp-tools-py"
            }
        }
    }
}
```

**VSCode** (`.vscode/mcp.json`):
```json
{
    "servers": {
        "mcp-tools-py": {
            "command": "mcp-tools-py",
            "args": ["--project-dir", "."]
        }
    }
}
```

**VSCode development mode:**
```json
{
    "servers": {
        "mcp-tools-py": {
            "command": "python",
            "args": ["-m", "src.main", "--project-dir", "."],
            "env": {
                "PYTHONPATH": "/path/to/mcp-tools-py"
            }
        }
    }
}
```



## Testing with MCP Inspector

```bash
npx @modelcontextprotocol/inspector mcp-tools-py --project-dir /path/to/project
```

## Available Tools

The server exposes 19 MCP tools.

| Tool | What it does |
|------|--------------|
| `run_pylint_check` | Static analysis; findings returned as an LLM-actionable prompt |
| `run_pytest_check` | Runs the test suite, parses the JSON report, summarises failures |
| `run_mypy_check` | Type checking driven by the project's `[tool.mypy]`, with configurable error codes |
| `run_ruff_check` | Ruff lint analysis, read-only |
| `run_ruff_fix` | Applies ruff's safe fixes in place; unsafe fixes are opt-in |
| `run_bandit_check` | Security lint |
| `run_deptry_check` | Declared dependencies vs. imports (deptry) |
| `run_vulture_check` | Dead-code detection against `vulture_whitelist.py` |
| `run_tach_check` | Architectural boundary validation from `tach.toml` |
| `run_lint_imports_check` | Import-contract validation from `.importlinter` |
| `run_format_code` | Runs isort then black, or ruff's import sort then `ruff format`, as `pyproject.toml` declares; `check_only` reports without writing |
| `list_symbols` | Top-level functions, classes and variables in a file |
| `find_references` | All references to a symbol across the project |
| `move_symbol` | Moves top-level symbols to another module, updating imports |
| `rename_symbol` | Renames a module-level symbol project-wide |
| `move_module` | Moves a module into another package, updating references |
| `get_library_source` | Resolves a dotted import path in the configured project environment and returns its source |
| `search_library_files` | Greps or globs inside an installed package's source files, including the standard library |
| `sleep` | Pauses execution for a given number of seconds |

Parameters for pylint, pytest and mypy are documented under [Features](#features).

## Development

### Setting up the development environment

```bash
# Clone the repository
git clone https://github.com/MarcusJellinghaus/mcp-tools-py.git
cd mcp-tools-py

# Create and activate a virtual environment
python -m venv .venv
# On Windows:
.venv\Scripts\activate
# On Unix/MacOS:
source .venv/bin/activate

# Install dependencies
pip install -e .

# Install development dependencies
pip install -e ".[dev]"
```

## Running with MCP Dev Tools

```bash
# Set the PYTHONPATH and run the server module using mcp dev
set PYTHONPATH=. && mcp dev src/server.py
```

## Contributing

Thank you for your interest! Bug reports, ideas and feedback are very welcome
as issues (security problems: see [SECURITY.md](SECURITY.md)). Issues here are
implemented through [MCP Coder](https://github.com/MarcusJellinghaus/mcp_coder)'s
own pipeline, so please open an issue instead of a pull request; see
[Contributing](CONTRIBUTING.md).

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

The MIT License is a permissive license that allows reuse with minimal restrictions. It permits use, copying, modification, and distribution with proper attribution.

## Links

- [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)
- [MCP Filesystem Tools](https://github.com/MarcusJellinghaus/mcp-workspace)
