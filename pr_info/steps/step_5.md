# Step 5 — Docs and help texts

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_5.md`) only.
Steps 1–4 are done, and the behaviour they describe is in the code. Update the docs and help
texts listed below to match. No behaviour change. Finish with the project's checks passing and one
commit.

## WHERE / WHAT

Core message everywhere: **put pytest config in `pyproject.toml` (recommended) or `pytest.toml`.**
INI files (`pytest.ini`, `.pytest.ini`, `tox.ini [pytest]`, `setup.cfg [tool:pytest]`) are not
read. When one wins, verify reports an error and every test run carries a message; runs without
an explicit path fall back to `tests`.

- `docs/pyproject-configuration.md`
  - Folder table (Kind/Declared in, ~line 129) and the auto-detection table (~line 439): the Tests
    row reads "`testpaths` in the pytest config: `[tool.pytest]` / `[tool.pytest.ini_options]` in
    `pyproject.toml`, or `[pytest]` in `pytest.toml`".
  - "Which tests `run_pytest_check` runs":
    - Step 3 becomes the pytest config's `testpaths`, in pytest's order:
      `pytest.toml` > `.pytest.toml` > (`pytest.ini` / `.pytest.ini`) > `pyproject.toml` > (`tox.ini` / `setup.cfg`).
    - `[tool.pytest]` and `pytest.toml` need a list of strings; `[tool.pytest.ini_options]` also accepts a string, split like pytest.
    - Replace the sentence "`pyproject.toml` wins over a `pytest.ini` alongside it…" with: an INI file that wins is not read; runs use `tests` (unless given a path) and every run carries a message; verify reports an error.
  - Limitations list:
    - Remove "string `testpaths`" and "`[tool.pytest]` instead of ini_options".
    - Keep "no `testpaths` with tests outside `tests/`".
    - Replace "`testpaths` only in `pytest.ini`, `tox.ini` or `setup.cfg`" with the INI-not-read rule.
    - Add the known limit: pytest locates its config from the test-path arguments upward, so a config file in `tests/` or a parent folder can win without mcp-tools-py noticing.
  - Add a short example with `pytest.toml`:
    ```toml
    [pytest]
    testpaths = ["tests"]
    ```
- `docs/user-config.md` (Known limitations, ~line 284): workers sizing sees `-n auto` in
  `pyproject.toml` and `pytest.toml` / `.pytest.toml` addopts. INI files and `-c` files are not seen.
- `docs/upgrade-notes.md`: new top entry `## pytest config read from pytest.toml and [tool.pytest]; INI files flagged (#346)`:
  - `testpaths` and addopts are read from `pytest.toml` / `.pytest.toml` and `[tool.pytest]`.
  - An `[tool.pytest.ini_options]` string `testpaths` is split.
  - An INI file that wins gives the verify item `pytest config` (`error`, actions `None` and `test`) and a message on every test run (the fallback run and explicit-path runs).
  - Move the config into `pyproject.toml` (recommended) or `pytest.toml`.
- `docs/architecture/architecture.md`: add a bullet for `utils/pytest_config_file.py` (pytest
  config locator shared by test-path resolution and `code_checker_pytest/pytest_config.py`). Adjust
  the `utils/project_config.py` bullet if it says test paths come from `pyproject.toml` only.
- `README.md`: line ~52 ("Test dirs from `[tool.pytest.ini_options] testpaths`") and line ~147
  (`--test-folder` default) → the pytest config's `testpaths` (`pyproject.toml` or `pytest.toml`).
  Line ~76: markers in `[tool.pytest.ini_options]` / `[tool.pytest]` / `pytest.toml`.
- `CONTRIBUTING.md` (~line 189) and `.claude/CLAUDE.md` (~line 110): markers are registered in the
  project's pytest config (`[tool.pytest.ini_options] markers` in `pyproject.toml` for this repo).
  Add one line: pytest config belongs in `pyproject.toml` (recommended) or `pytest.toml`.
- Help texts "Defaults to `[tool.pytest.ini_options] testpaths`, then 'tests'" become "Defaults to
  the pytest config's `testpaths` (`pyproject.toml` or `pytest.toml`), then 'tests'" in:
  - `src/mcp_tools_py/main.py` (~line 91)
  - `src/mcp_tools_py/server.py` (~lines 143, 207)
  - `src/mcp_tools_py/code_checker_pytest/runners.py` (~lines 156, 473)
  - `src/mcp_tools_py/utils/tool_context.py` (~line 64)
- The `markers` help text in `src/mcp_tools_py/checker_tools/pytest_tool.py` (~line 131), "`markers`
  in `[tool.pytest.ini_options]` / `[tool.pytest]`", also names `[pytest]` in `pytest.toml`.

## HOW

Text only. Search for any remaining `[tool.pytest` mentions (covers both `[tool.pytest]` and
`[tool.pytest.ini_options]`) in `src/`, `docs/`, `README.md` and `CONTRIBUTING.md`; update those
that describe where pytest config is read and leave out `pytest.toml`. Leave places that correctly describe
`[tool.pytest.ini_options]` alone, e.g. the pytest-timeout note in `docs/pyproject-configuration.md`.
If a test asserts a help text (e.g. the `--test-folder` help in `main.py`), update its expectation.

## ALGORITHM / DATA

None. Documentation only.

## Tests

None new. Existing tests that pin help-text wording are updated to the new text.
