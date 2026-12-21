# Step 3 — `pytest config` verify item

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_3.md`) only.
Steps 1–2 are done: `mcp_tools_py.utils.pytest_config_file.locate_pytest_config` returns a
`PytestConfigFile` whose `problem` is set for an INI winner or both pyproject tables. Use TDD:
write the tests listed below first, then the implementation. Move symbols with the refactoring
tools (`move_symbol`, `rename_symbol`). Finish with the project's checks passing and one commit.

## WHERE

- `src/mcp_tools_py/toolkit.py`: `_distribution_items` and `_PYTEST_COV_NOTE` move out; `verify` docstring
- `src/mcp_tools_py/toolkit_pytest.py`: receives them; `_distribution_items` is renamed `pytest_verify_items`
- `tests/test_toolkit_verify.py`

Why the move: `toolkit.py` has 748 lines and the file-size limit is 750. The new item belongs with
the other pytest verify items, so the whole helper moves.

## WHAT

```python
# toolkit_pytest.py
PYTEST_CONFIG_ITEM = "pytest config"

def pytest_verify_items(context: ToolContext) -> list[VerifyItem]:
    """pytest-json-report and pytest-cov items, plus a "pytest config" error item
    when the project's pytest config can't be read."""
```

`PythonToolkit.verify` calls `*pytest_verify_items(context)` where it called
`*_distribution_items(context)`. That is inside the existing `action in (None, "test")` branch, so
nothing changes for `format` / `check`.

## HOW

- `move_symbol` `_distribution_items`, `_PYTEST_COV_NOTE` from `toolkit.py` to `toolkit_pytest.py`,
  then `rename_symbol` `_distribution_items` → `pytest_verify_items`. Do not name it `test_*`:
  pytest would collect an imported `test_*` function as a test.
- `toolkit_pytest.py` imports `locate_pytest_config` from `mcp_tools_py.utils.pytest_config_file`
  and `read_pyproject_tool_tables` from `mcp_tools_py.utils.project_config`. It must not import
  `mcp_tools_py.toolkit`.
- Extend the `verify` docstring: for None and "test", a pytest config mcp-tools-py can't read adds
  one "error" item named `pytest config`.

## ALGORITHM

```
items = [json-report item, cov item]   # unchanged logic
# lazy loader: an invalid pyproject.toml is reported only when no dedicated file wins
try: config = locate_pytest_config(context.project_dir, lambda: read_pyproject_tool_tables(context.project_dir))
except (ValueError, OSError) as exc: return items + [VerifyItem(PYTEST_CONFIG_ITEM, "error", str(exc))]
if config.problem: items.append(VerifyItem(PYTEST_CONFIG_ITEM, "error", config.problem))
return items
```

## DATA

- No item when the config is fine, so `test_healthy_environment_is_all_ok` keeps 16 items.
- An `error` item named `pytest config`: the message is the `problem` text (it names the file and says to move the config into `pyproject.toml` (recommended) or `pytest.toml`), or the `ValueError` text for invalid TOML.

## Tests (write first) — `tests/test_toolkit_verify.py`

- A `pytest.ini` next to a ruff `pyproject.toml`: `verify(tmp_path)` and `verify(tmp_path, "test")`
  each contain one `pytest config` error whose message contains `pytest.ini`, `pyproject.toml`
  and `pytest.toml`.
- Same project: `verify(tmp_path, "format")` and `verify(tmp_path, "check")` contain no `pytest config` item.
- `setup.cfg [tool:pytest]` only → error names `setup.cfg`.
- Both `[tool.pytest]` and `[tool.pytest.ini_options]` non-empty → `pytest config` error.
- An invalid `pytest.toml` → `pytest config` error naming `pytest.toml`.
- `pytest.toml` with `[pytest]` → no `pytest config` item.
- A valid `pytest.toml` next to an invalid `pyproject.toml` → no `pytest config` item.
- Existing tests that import or patch `_distribution_items` / `_PYTEST_COV_NOTE` use the new location and name.
