# Summary — Run the toolkit contract test against PythonToolkit (#345)

Part of MarcusJellinghaus/mcp_coder#1945 (test-tiers epic). Upstream dependency
MarcusJellinghaus/mcp-coder-utils#101 is merged (PR #102).

## Goal

Add one unit-tier test that runs the shared toolkit contract check,
`mcp_coder_utils.toolkit_contract.check_toolkit`, against `PythonToolkit` on a
throwaway sample project and asserts it reports no problems.

## Architectural / design changes

None in `src/`. This is a test-only change:

- **New contract test:** this repo's CI now catches changes here that break the
  shapes the toolkit contract requires (`describe`, `run`, finding keys,
  `fix_text`, `verify`, `prompt_fragments`).
- **Sample project lives in `tmp_path`:** a small `_write_*` helper builds it;
  nothing is checked in. A checked-in failing test under `tests/` would be
  collected by this repo's own suite (`testpaths = ["tests"]`).
- **Direct upstream import:** the test imports `mcp_coder_utils.toolkit_contract`
  directly, with no shim. The `mcp_coder_utils_isolation` import contract covers
  `src` only, and tests already import `mcp_coder_utils`.
- **Unmarked (unit tier):** same tier as the existing real
  `PythonToolkit().run(...)` tests in `tests/test_toolkit_test.py`.
- **`PythonToolkit()` with no config:** the test also guards that the default
  (no-config) path keeps conforming.

### Upstream API used

```python
check_toolkit(toolkit: Toolkit, project_dir: Path, *, failing_request: str = "test@quick") -> list[str]
```

The check runs `failing_request` twice: both runs must return status
`findings` with non-empty findings, a non-empty `fix_text`, and the same
finding keys. It also checks the shapes of `describe()`, `verify()` for every
declared action, and `prompt_fragments()`. Warnings and errors inside
`verify()` items are not problems. The return value is an empty list when the
toolkit conforms.

## Files

| Path | Change |
|------|--------|
| `tests/test_toolkit_contract.py` | **Create** — sample-project helper + one contract test |

No other files change. No new dependencies, markers or config.

## Steps

1. `step_1.md` — add `tests/test_toolkit_contract.py` (one commit).
