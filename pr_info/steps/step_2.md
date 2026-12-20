# Step 2 — `check_instructions.unattended` uses the effective list

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`).
Step 1 (`resolve_excluded_markers`) is done. Write the tests first, then the code,
until the project's checks pass. One commit.

## WHERE

- `src/mcp_tools_py/toolkit_pytest.py` — new function `unattended_instructions`.
- `src/mcp_tools_py/toolkit.py` — `PythonToolkit.prompt_fragments`.
- `tests/test_toolkit.py` — `TestPromptFragments`.

## WHAT

```python
# toolkit_pytest.py
def unattended_instructions(excluded: list[str] | str, extra_args: list[str]) -> str:
    """The `check_instructions.unattended` prompt fragment.

    Returns:
        "" for an invalid config (an error string); a no-filter sentence for
        `[]`; otherwise the markers/extra_args instruction.
    """
```

## HOW

- Move the current `check_instructions.unattended` text from `prompt_fragments` into
  `unattended_instructions`, replacing `UNATTENDED_EXCLUDED_MARKERS` with `excluded`
  and `_STRICT_MARKERS_OFF` with `extra_args`. Wording otherwise unchanged.
- `prompt_fragments`:
  `"check_instructions.unattended": unattended_instructions(resolve_excluded_markers(self.config, UNATTENDED_EXCLUDED_MARKERS), _STRICT_MARKERS_OFF)`;
  drop the now-unused local `names` and, if unused, the `json` import of `toolkit.py`.
- Update the `prompt_fragments` docstring: the fragment follows `external-markers`, `""` when it is invalid.
- No text may contain the word "external" (existing test).

## ALGORITHM

```
if isinstance(excluded, str): return ""
if not excluded:
    return "When you run `mcp__mcp-tools-py__run_pytest_check`, pass no `markers` filter: this project's unattended runs deselect no tests."
names = ", ".join(m.removeprefix("not ") for m in excluded)
return <existing text with json.dumps(excluded), json.dumps(extra_args), names>
```

## DATA

`str` — the fragment text.

## Tests (write first)

In `TestPromptFragments` (`tests/test_toolkit.py`):

- Existing `test_unattended_instructions` stays unchanged (default path).
- `PythonToolkit({"external-markers": ["mssql_integration"]})`: text contains
  `"not mssql_integration"`, no default entry such as `"not claude_cli_integration"`,
  and no `"external"`.
- `PythonToolkit({"external-markers": []})`: text is non-empty, contains `"no `markers` filter"`,
  no `"not "` entries, no `"external"`.
- `PythonToolkit({"external-markers": "x"})`: fragment is `""`; `prompt_fragments()` does not raise.
