# Step 2 — read_pytest_config uses the locator; real file name in source labels

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`) only.
Step 1 is done: `mcp_tools_py.utils.pytest_config_file` provides `locate_pytest_config`,
`PytestConfigFile` and `TOML_CONFIG_FILES`. Use TDD: adjust and add the tests listed below
first, then the implementation. Finish with the project's checks passing and one commit.

## WHERE

- `src/mcp_tools_py/code_checker_pytest/pytest_config.py`
- `src/mcp_tools_py/code_checker_pytest/coverage.py` (`_option_part`)
- `src/mcp_tools_py/code_checker_pytest/workers.py` (`_SOURCE_LABELS`)
- `src/mcp_tools_py/checker_tools/pytest_tool.py` (`_DEFAULT_SOURCES`)
- Tests: `tests/test_code_checker_pytest/test_pytest_config.py`, `test_effective_config.py`,
  `test_coverage.py`, `test_marker_hint.py`, `test_config_notes_reply.py`, and the workers tests
  (`test_workers_resolve.py`) when they need it

## WHAT

```python
@dataclass(frozen=True)
class PytestConfig:
    addopts: list[str]
    markers: list[str]
    strict_markers: bool | None
    strict: bool | None
    not_read: str | None = None
    source: str = "pyproject.toml"   # new: the file the values come from

def read_pytest_config(project_dir: str) -> PytestConfig | None  # signature unchanged
```

`effective_config`: `ini_source = override.source if override else (config.source if config else "pyproject.toml")`.

Label checks use `TOML_CONFIG_FILES` from `mcp_tools_py.utils.pytest_config_file`:
- `addopts_notes`: `INI_WAY_OUT if effective.ini_source in TOML_CONFIG_FILES else None`
- `pytest_tool._DEFAULT_SOURCES = (*TOML_CONFIG_FILES, "-o", "PYTEST_ADDOPTS")`
- `coverage._option_part`: `if option.source in (*TOML_CONFIG_FILES, "-o"):`
- `workers`: drop the `_SOURCE_LABELS` dict; `source = f"{n.source} addopts" if n.source in (*TOML_CONFIG_FILES, "-o") else n.source`

## HOW

- `pytest_config.py` imports `locate_pytest_config`, `TOML_CONFIG_FILES` from
  `mcp_tools_py.utils.pytest_config_file`, and keeps importing `read_pyproject_tool_tables`. The
  existing test patches `read_pyproject_tool_tables` there.
- The now-unused imports of `DEDICATED_FILES` / `_fallback_file` / `os` in `pytest_config.py` go
  away if nothing else uses them.
- Update the docstrings that name `pyproject.toml` as the only source (`PytestConfig`,
  `OptionValue.source`, `EffectiveConfig.not_read` / `ini_source`, `read_pytest_config`).

## ALGORITHM

`read_pytest_config`:
```
root = Path(project_dir)
try: config = locate_pytest_config(root, lambda: read_pyproject_tool_tables(root))
except (ValueError, OSError): return None
# lazy loader: pyproject.toml is parsed only when no dedicated file wins, so an invalid
# pyproject.toml next to pytest.toml / pytest.ini doesn't give None (pytest's precedence)
if config.problem: return PytestConfig([], [], None, None, config.name) if config.name != "pyproject.toml" else None  # both tables: unreadable, as today
table, is_ini = config.table, config.ini_style
return PytestConfig(_read_addopts(table.get("addopts"), is_ini), _read_markers(...), _read_strict(...), _read_strict(...), source=config.name or "pyproject.toml")
```

## DATA

- `PytestConfig.source`: `"pyproject.toml"`, `"pytest.toml"` or `".pytest.toml"`.
- `OptionValue.source` / `EffectiveConfig.ini_source` for config addopts now carry that name. The
  "addopts (pytest.toml): …" note and the "-n 4 from pytest.toml addopts" workers text follow from
  it.
- The `not_read` note text stays `"pytest config is in <file>, not read"`, for INI winners and `-c`.

## Tests (write first)

`test_pytest_config.py`:
- `TestDedicatedFiles`: `pytest.ini` / `.pytest.ini` (even empty) → `not_read` names the file. An
  empty `pytest.toml` / `.pytest.toml` → `PytestConfig([], [], None, None, source=<name>)`, not
  `not_read`. `pytest.toml` with `[pytest] addopts = ["-x"]`, `markers = ["slow"]` → read in TOML
  mode with `source="pytest.toml"`. A string `addopts` in `pytest.toml` is ignored (TOML mode).
  `test_first_in_order_wins`: `pytest.ini` + `.pytest.toml` → `.pytest.toml` is read.
- An invalid `pytest.toml` → `None`.
- A valid `pytest.toml` with `[pytest] addopts = ["-x"]` next to an invalid `pyproject.toml` →
  `PytestConfig(["-x"], [], None, None, source="pytest.toml")`. A `pytest.ini` next to an invalid
  `pyproject.toml` → `not_read == "pytest.ini"`.
- `TestFallbackFiles`: unchanged expectations (`not_read` names the file); adjust only what the
  move breaks.
- `TestUnreadable.test_both_tables_non_empty` stays `None`.

`test_effective_config.py`: with `pytest.toml` `[pytest] addopts = ["-m", "slow"]` →
`ini_source == "pytest.toml"`, `m.source == "pytest.toml"`. `addopts_notes` shows
`addopts (pytest.toml): …` with the `-o addopts=` way out. Tests that used `pytest.toml` /
`.pytest.toml` as the "not read" example switch to `pytest.ini`.

`test_coverage.py`: `selection_line` labels a `pytest.toml` `-m` as `addopts -m '…'`.
`test_pytest_ini_not_read` keeps passing.

`test_marker_hint.py`, `test_config_notes_reply.py`: switch any `pytest.toml` "not read" case to
`pytest.ini`. Add one case where markers come from `pytest.toml` and the hint uses them.

Workers: a numeric `-n` in `pytest.toml` addopts → the workers line says `from pytest.toml addopts`.
