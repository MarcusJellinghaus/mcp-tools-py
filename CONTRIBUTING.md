# Contributing to MCP Tools Py

## Table of Contents

- [How to contribute](#how-to-contribute)
- [Development Environment Setup](#development-environment-setup)
- [Development Workflow](#development-workflow)
- [Code Quality Standards](#code-quality-standards)
- [Testing](#testing)
- [Project Structure](#project-structure)
- [Submitting Changes](#submitting-changes)
- [Development Tools](#development-tools)

## How to contribute

Thank you for your interest in MCP Tools Py! These contributions help most:

- **Bug reports**, ideally with reproduction steps. Security problems are the
  exception: report them privately as described in [SECURITY.md](SECURITY.md),
  not as a public issue.
- **Ideas and feedback**, as new issues or comments on existing ones.
- **Reports from using MCP Tools Py on your own projects**: what worked, what
  didn't.

MCP Tools Py is developed with
[MCP Coder](https://github.com/MarcusJellinghaus/mcp_coder):

- **Issues are implemented through mcp-coder's own pipeline, with the
  maintainer reviewing at the gates. Please don't start on an implementation.**
  The pipeline runs refine → plan → plan review → implement → code review →
  PR → merge ([Development Process](https://github.com/MarcusJellinghaus/mcp_coder/blob/main/docs/processes-prompts/development-process.md)).
- So please open an issue instead of a pull request, also for typos and small
  docs fixes.

The maintainer reads new issues and comments first; the automated workflows
don't act on them until then (see [SECURITY.md](SECURITY.md)).

The rest of this document describes the developer setup, checks and tests.

## Development Environment Setup

### Prerequisites

- Python 3.11 or higher
- git
- A code editor (VSCode recommended for optimal development experience)

### Initial Setup

1. **Clone the repository:**
   ```bash
   git clone https://github.com/MarcusJellinghaus/mcp-tools-py.git
   cd mcp-tools-py
   ```

2. **Create and activate virtual environment:**
   ```bash
   python -m venv .venv
   
   # On Windows:
   .venv\Scripts\activate
   
   # On Unix/macOS:
   source .venv/bin/activate
   ```

3. **Install development dependencies:**
   ```bash
   pip install -e ".[dev]"
   ```

4. **Verify installation:**
   ```bash
   mcp-tools-py --help
   pytest --version
   ```

## Development Workflow

### Daily Development Process

**For regular code changes (functions, bug fixes, features):**

1. Make your code changes
2. Test your changes (no reinstall needed)
3. Run quality checks before committing

**When you need to reinstall (entry points, dependencies, metadata changes):**

1. Run the reinstall script:
   ```bash
   call tools\reinstall_local.bat
   ```
   It runs `mcp-coder install --source local` against this repo, so it needs an
   mcp-coder **outside** the repo `.venv`: a tool env with
   `pip install "mcp-coder[python]"` on `PATH`, or `MCP_CODER_VENV_PATH` set to
   its `Scripts`/`bin` directory. Without one it stops with that hint.

2. This is needed when you modify:
   - Entry points in `pyproject.toml`
   - Dependencies in `pyproject.toml`
   - Package metadata

### Quality Assurance Process

After each change, run:

1. **Run ruff checks:**
   ```bash
   ruff check src tests tools
   ```

2. **Run pytest checks:**
   ```bash
   pytest tests/
   ```

3. **Run mypy checks:**
   ```bash
   mypy src tests tools
   ```

From Claude Code, use the MCP tools instead: `run_ruff_check`, `run_pytest_check`, `run_mypy_check`.

### Code Formatting

Format your code before committing:

```bash
ruff check --select I --fix src tests tools   # Import sorting
ruff format src tests tools                   # Code formatting
```

Or call the `run_format_code` MCP tool, which runs the same two steps because
`pyproject.toml` declares `formatter = "ruff"`.

## Code Quality Standards

### Python Guidelines

We use **Python 3.11+** with modern type hints:

- ✅ Use `dict, list, |` instead of `from typing import Dict, List, Union`
- ✅ Provide type hints for all functions (compliant with the `[tool.mypy]` settings in `pyproject.toml`)
- ✅ Follow DRY principle - keep code concise
- ✅ Use absolute imports
- ✅ Use 4 spaces for indentation
- ✅ Only catch exceptions when truly required
- ✅ Focus on functionality - don't hide unexpected exceptions

### Documentation Standards

- **Google-style docstrings** for all public functions
- No docstrings needed for internal functions and unit tests
- Logging.debug statements don't need documentation

### Project Structure

```
mcp-tools-py/
├── src/                          # Main source code
│   ├── main.py                   # Entry point
│   ├── server.py                 # MCP server implementation
│   ├── code_checker_pylint/     # Pylint functionality
│   ├── code_checker_pytest/     # Pytest functionality
│   ├── code_checker_mypy/       # Mypy functionality
│   └── utils/                    # Shared utilities
├── tests/                        # Test files
│   ├── test_*.py                 # Unit tests
│   └── testdata/                 # Test data organized by test file
│       └── test_[name]/          # Test data for specific test file
├── tools/                        # Development scripts
└── PR_Info/                      # Explanatory documents for PRs
```

### Test Data Organization

Create test data in: `tests/testdata/[name of the python test file]/`

Example:
- Test file: `tests/test_server.py`
- Test data: `tests/testdata/test_server/sample_config.json`

## Testing

### Testing Framework

We use **pytest** for testing with specific guidelines:

- Test functionality, not logging output (avoid `caplog`)
- Unit tests must be independent and repeatable
- Clean up side effects after each test
- Import code from `src` folder

### Running Tests

```bash
# Run all tests
pytest

# Run specific test file
pytest tests/test_server.py

# Run with verbose output
pytest -v

# Run with coverage
pytest --cov=src
```

### Test Categories

The only marker is `integration`, for tests that need external resources.
Register any new marker in the project's pytest config
(`[tool.pytest.ini_options] markers` in `pyproject.toml` for this repo):
`--strict-markers` makes an unregistered marker an error. pytest config
belongs in `pyproject.toml` (recommended) or `pytest.toml`.

```bash
# Unit tests only (fast)
pytest -m "not integration"

# Integration tests only
pytest -m integration
```

## Submitting Changes

### Before Submitting

1. **Run the checks** in [Quality Assurance Process](#quality-assurance-process).
   All must pass.

2. **pylint** runs in CI on every push; to run it locally:
   ```bash
   pylint ./src ./tests ./tools
   ```

3. **Format the code** as in [Code Formatting](#code-formatting).

### Pull Request Guidelines

Pull requests come from the maintainer and the mcp-coder pipeline; from outside,
please [open an issue](#how-to-contribute) instead. For these pull requests:

1. **Create descriptive commit messages**
2. **Reference issues** when applicable
3. **Include test coverage** for new features
4. **Update documentation** if needed
5. **Keep PRs focused** - one feature/fix per PR

### PR Review Process

CI (`.github/workflows/ci.yml`) runs these checks, and all must pass:

- **Code:** ruff format, ruff, pylint, mypy (strict, also for Windows)
- **Tests:** unit and integration tests; unit tests also on Windows and Python 3.14. Coverage, with diff coverage on PRs, is reported in the job summary, not enforced
- **Architecture and dependencies:** import-linter, tach, vulture, deptry
- **Repo hygiene:** file size, no URL dependencies, no forbidden folders (such as `pr_info/` or `.scratch/`) in PRs

`ci.yml` is the source of truth for the exact commands.

## Development Tools

Code-quality checks have no wrapper scripts: run the tool directly (see
[Quality Assurance Process](#quality-assurance-process)) or, from Claude Code,
use the matching `mcp-tools-py` MCP tool.

The `tools/` directory holds the scripts that have no MCP equivalent. Each has
a `.sh` and a `.bat` version; run them from the project root.

- `reinstall_local` - Reinstall the package in editable mode (see above)
- `tach_docs` - Regenerate `docs/architecture/dependencies/dependency_graph.html`
- `pydeps_graph` - Generate the pydeps dependency graph (`.dot`, plus `.svg` if GraphViz is installed)

Plus `get_time.sh` / `get_duration.sh` for timing manual tests, and Python
scripts used by CI (`read_github_deps.py`, `check_no_url_deps.py`,
`ci_coverage_summary.py`).

## Advanced Development

### MCP Inspector Testing

Test your changes with MCP Inspector:

```bash
# For development mode
npx @modelcontextprotocol/inspector python -m src.main --project-dir .

# For installed package
npx @modelcontextprotocol/inspector mcp-tools-py --project-dir .
```

### VSCode Integration Testing

See `tests/manual_vscode_testing.md` for comprehensive VSCode integration testing procedures.

### Logging and Debugging

- Use `--log-level DEBUG` for detailed logging
- Log files are created in `project_dir/logs/` by default
- Use `--console-only` to disable file logging during development
- Use `--keep-temp-files` to inspect temporary files when debugging test failures

## Getting Help

- **Issues**: Create GitHub issues for bugs or feature requests
- **Discussions**: Use GitHub Discussions for questions
- **Documentation**: Check README.md and INSTALL.md first
- **CI Failures**: Check the logs and run the same commands locally

## Important Notes

⚠️ **Code Changes and Restarts**: When code gets changed or edited, the current LLM session cannot use the updated code immediately. A new start is required. Make sure to inform users about this.

🔧 **MCP Server Logs**: The MCP server creates log files. When functionality isn't working as expected, always ask users for log files to analyze problems in detail.

📁 **PR Documentation**: While analyzing problems and doing fixes, you might create explanatory documents. Store them in the `PR_Info/` folder - these are useful for the PR but can be removed afterward.

---

**Thank you!** Your bug reports, ideas and feedback help make MCP Tools Py better for everyone.
