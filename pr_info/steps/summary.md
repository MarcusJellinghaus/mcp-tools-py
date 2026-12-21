# Summary — Read pytest config from pyproject.toml and pytest.toml; flag INI config files (#346)

Part of MarcusJellinghaus/mcp_coder#1945 (test-tiers epic).

## Goal

mcp-tools-py reads pytest config the way pytest 9 locates it, for the TOML formats:

- `pyproject.toml`: `[tool.pytest]` (native TOML) and `[tool.pytest.ini_options]` (INI-style), all values including `testpaths`.
- `pytest.toml` / `.pytest.toml`: the `[pytest]` table (native TOML). The first existing file wins, even when it is empty.
- INI config files (`pytest.ini`, `.pytest.ini`, `tox.ini [pytest]`, `setup.cfg [tool:pytest]`) are **not parsed**. When one wins:
  - every test run carries a message naming the file; runs without an explicit path keep the `tests` fallback;
  - `PythonToolkit.verify` (actions `None` and `test`) returns an `error` item `pytest config` naming the file.
- Both `[tool.pytest]` and `[tool.pytest.ini_options]` non-empty (pytest rejects that) is treated the same way.

Precedence (pytest 9, first match wins, never merged):
`pytest.toml` > `.pytest.toml` > `pytest.ini` > `.pytest.ini` (these four win even when empty) > `pyproject.toml` (with a pytest table) > `tox.ini [pytest]` > `setup.cfg [tool:pytest]`.

## Architectural / design changes

1. **One shared locator in `utils`** — new module `src/mcp_tools_py/utils/pytest_config_file.py`.
   - The locator answers one question: which file pytest reads, and what pytest table it has.
   - It lives in `utils` because import-linter forbids `utils` → `code_checker_pytest`. Both the test-path code (`utils/project_config.py`) and the addopts/markers code (`code_checker_pytest/pytest_config.py`) use it, so test paths and addopts can no longer disagree about which file wins.
   - `DEDICATED_FILES`, `_FALLBACK_FILES` and `_fallback_file` move here from `pytest_config.py`.
   - It takes a loader for the `[tool]` tables of `pyproject.toml` as an argument, called only when no dedicated file wins (an invalid `pyproject.toml` next to `pytest.toml` / `pytest.ini` is never parsed, as in pytest). That avoids a circular import with `project_config.py`, which owns `_load_pyproject`. It parses `pytest.toml` / `.pytest.toml` itself.
   - It returns a small frozen dataclass `PytestConfigFile(name, table, ini_style, problem)`. `problem` is the user-facing message for an INI winner or for both pyproject tables being non-empty.
2. **Value parsing stays where it is.**
   - `testpaths`: `project_config._read_test_dirs`. TOML mode must be a list of strings. INI mode accepts a string (`shlex.split`) or a list.
   - `addopts`, `markers`, strict keys: `pytest_config.read_pytest_config`, unchanged parsers.
3. **The config source label carries the real file name.**
   - `PytestConfig` gains `source` (default `"pyproject.toml"`), and `effective_config` uses it as `ini_source`.
   - A shared constant `TOML_CONFIG_FILES = ("pytest.toml", ".pytest.toml", "pyproject.toml")` replaces the hardcoded `"pyproject.toml"` checks in `pytest_config.py`, `pytest_tool._DEFAULT_SOURCES`, `coverage._option_part` and `workers._SOURCE_LABELS`. The workers dict becomes one rule: `f"{source} addopts"`.
4. **Run message through the existing channel.** `resolve_test_paths` returns `(["tests"], "<problem>. Running 'tests'.")` when the config has a problem. It locates the config with the same lazy pyproject loader as `read_pytest_config` and verify, so a valid `pytest.toml` next to an invalid `pyproject.toml` doesn't raise. That `test_paths_note` already reaches the MCP reply, the toolkit `_run_test` notes and the unattended runs, so no new plumbing is needed. Explicit-path runs (`--test-folder`, test paths in `extra_args`) skip the fallback, so `check_code_with_pytest` sets their `test_paths_note` from a new never-raising `project_config.pytest_config_problem` (step 4). Every test run then carries the message.
5. **Verify item.**
   - `_distribution_items` and `_PYTEST_COV_NOTE` move from `toolkit.py` (748 lines, limit 750) to `toolkit_pytest.py`.
   - `_distribution_items` is renamed `pytest_verify_items` and also returns the `pytest config` error item.
   - `verify` already calls it only for actions `None` and `test`, never under `format` or `check`.
   - No item is added for a healthy config, so the item counts in existing verify tests stay unchanged.
6. **Unchanged:**
   - `-c <file>` keeps its "not read" note.
   - A project without a config file keeps the `tests` fallback.
   - `--test-folder` still wins.
   - pytest can locate a config file from the test-path arguments upward without mcp-tools-py noticing. This known limit is now documented.

## Files

Created:
- `src/mcp_tools_py/utils/pytest_config_file.py`
- `tests/test_pytest_config_file.py`
- `pr_info/steps/summary.md`, `pr_info/steps/step_1.md` … `step_5.md`

Modified (source):
- `src/mcp_tools_py/utils/project_config.py`: `_read_test_dirs` uses the locator; `resolve_test_paths` problem note and lazy loader; `pytest_config_problem`; docstrings
- `src/mcp_tools_py/code_checker_pytest/pytest_config.py`: symbols moved out, `read_pytest_config` uses the locator, `PytestConfig.source`, labels
- `src/mcp_tools_py/code_checker_pytest/coverage.py`: label check
- `src/mcp_tools_py/code_checker_pytest/workers.py`: label rule
- `src/mcp_tools_py/code_checker_pytest/runners.py`: problem note on explicit-path runs, `test_paths_note` docstring, help text
- `src/mcp_tools_py/checker_tools/pytest_tool.py`: `_DEFAULT_SOURCES`
- `src/mcp_tools_py/toolkit.py`: `_distribution_items` moved out; `verify` docstring
- `src/mcp_tools_py/toolkit_pytest.py`: `pytest_verify_items`
- `src/mcp_tools_py/main.py`, `src/mcp_tools_py/server.py`, `src/mcp_tools_py/utils/tool_context.py`: help texts

Modified (tests):
- `tests/test_project_config.py`, `tests/test_resolve_test_paths.py`, `tests/test_code_checker_pytest/test_test_paths_runner.py`
- `tests/test_code_checker_pytest/test_pytest_config.py`, `test_effective_config.py`, `test_coverage.py`, `test_marker_hint.py`, `test_config_notes_reply.py`, `test_workers_resolve.py` (as needed)
- `tests/test_toolkit_verify.py`

Modified (docs):
- `docs/pyproject-configuration.md`, `docs/user-config.md`, `docs/upgrade-notes.md`, `docs/architecture/architecture.md`
- `README.md`, `CONTRIBUTING.md`, `.claude/CLAUDE.md`

## Steps

1. Locator plus test paths (`utils`).
2. `read_pytest_config` uses the locator; real file name in the source labels.
3. `pytest config` verify item.
4. Config-problem note on explicit-path runs.
5. Docs and help texts.
