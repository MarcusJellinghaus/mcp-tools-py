# Step 3 — `unattended_groups`: the pure group plan

## LLM prompt

Read `pr_info/steps/summary.md` for context, then implement this step
(`pr_info/steps/step_3.md`) only. Write the tests first, then the function. Run
`run_pylint_check`, `run_pytest_check(markers=["not integration"])` and `run_mypy_check`;
all must pass. Run `run_format_code`, then commit with one commit for this step.

## WHERE

- `src/mcp_tools_py/toolkit_pytest.py` — new function
- `tests/test_toolkit_unattended.py` — new test file (class `TestUnattendedGroups`)

## WHAT

```python
def unattended_groups(
    registered: list[str], excluded: list[str]
) -> list[tuple[str, list[str]]]:
    """The pytest groups of `test@unattended`, in run order."""
```

- `registered`: marker names from `_registered_markers` (may contain duplicates).
- `excluded`: `UNATTENDED_EXCLUDED_MARKERS`-style entries (`"not <name>"`).

## ALGORITHM

```
excluded_names = {m.removeprefix("not ") for m in excluded}
names = [n for n in dict.fromkeys(registered)            # dedupe, keep first
         if n.endswith("integration") and n not in excluded_names]
groups = [("unit", [*(f"not {n}" for n in names), *excluded])]
for i, name in enumerate(names):
    groups.append((name, [name, *excluded, *(f"not {n}" for n in names[:i])]))
return groups
```

## DATA

`[(group_name, markers), ...]` — `markers` is the list passed as `markers=` to
`check_code_with_pytest`, which joins it with `" and "`. The unit group is always first
and always present.

Example: `registered=["integration", "git_integration", "llm_integration", "slow"]`,
`excluded=["not llm_integration"]` →

```python
[
    ("unit", ["not integration", "not git_integration", "not llm_integration"]),
    ("integration", ["integration", "not llm_integration"]),
    ("git_integration", ["git_integration", "not llm_integration", "not integration"]),
]
```

## Tests (write first) — `tests/test_toolkit_unattended.py`

Import `UNATTENDED_EXCLUDED_MARKERS` from `mcp_tools_py.toolkit` and
`unattended_groups` from `mcp_tools_py.toolkit_pytest`.

- no registered markers → `[("unit", UNATTENDED_EXCLUDED_MARKERS)]`
- order follows `registered`; unit first; filters as in the example above
- a later group excludes every earlier marker group (two-marker test runs once)
- an excluded marker that is registered gets no group and appears once in the unit filter
- an excluded marker that is not registered stays in every filter
- duplicate registered names give one group
- non-`integration` markers (`slow`, `skip`) give no group and no unit filter entry
