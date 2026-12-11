# Step 2 — Pure diagnosis of an empty marker group: `diagnose_group`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`
> only. TDD: write the tests first, then the function. Run mypy, ruff and the
> pytest file named below, then `run_format_code`, then commit this step as
> one commit.

## WHERE

- `src/mcp_tools_py/toolkit_pytest.py`: a new public function, placed after
  `unattended_groups`.
- `tests/test_toolkit_markers.py`: the file already exists. Extend it with
  `edit_file` (not `save_file`): add `TestDiagnoseGroup` (and, in step 3,
  `TestCollectMarks`) next to the existing `TestQuickMarkerSelection`,
  `TestMarkerReadPath` and `TestQuickMarkerRealRun` classes, and leave those
  classes unchanged.

## WHAT

```python
def diagnose_group(
    name: str,
    earlier: list[str],
    excluded: list[str],
    marks: dict[str, list[str]],
) -> str | None:
    """Why the `test@unattended` group of marker `name` selects no tests.

    Args:
        name: The group's marker.
        earlier: The integration group markers that run before it, in run order.
        excluded: Filter entries of the form "not <name>" (UNATTENDED_EXCLUDED_MARKERS).
        marks: Marker names per collected test node id.

    Returns:
        The WARNING text, or None when the group selects at least one test.
    """
```

## ALGORITHM

```
carriers = [m for m in marks.values() if name in m]
if not carriers: return f'pytest marker "{name}": registered, but no test uses it - remove it from the markers list'
for each carrier: hit = excluded names it carries -> count as excluded (remember names, in `excluded` order)
                  elif prior = earlier groups it carries -> count as ran, remember prior[0]
                  else: return None   # this test is selected
build the message from (n_excluded, excluded names, n_ran, group names), see summary table
```

Message rules, taken from the `summary.md` table:

- Only excluded: `pytest marker "{name}": no tests selected - its {N} tests also carry {names} (excluded). Remove the marker or the second tag`
- Only ran: `pytest marker "{name}": no tests selected - its {N} tests already run in group {groups}`
- Mixed: `pytest marker "{name}": no tests selected - of its {N} tests, {a} also carry {names} (excluded), {b} already run in group {groups}`
- `{names}` / `{groups}` are each item quoted and joined by `", "`.
  `group` becomes `groups` for more than one. When the count before it is 1,
  `tests` becomes `test` and `carry` becomes `carries` (e.g.
  `its 1 test also carries`, or `of its 3 tests, 1 also carries …` in the mixed
  case). Use a tiny local helper for the quoting and plural forms; no extra
  module.

## DATA

`marks` maps a node id to a list of marker names, e.g.
`{"tests/test_a.py::T::test_x": ["claude_cli_integration", "integration"]}`.
The function returns a `str` or `None`.

## Tests (write first), in `tests/test_toolkit_markers.py`, class `TestDiagnoseGroup`

Use `excluded = ["not claude_cli_integration", "not llm_integration"]`.

1. No carrier → the exact "registered, but no test uses it" message.
2. Two carriers, both with `claude_cli_integration` → the exact message from
   the issue (`its 2 tests also carry "claude_cli_integration" (excluded). Remove the marker or the second tag`).
3. Four carriers that all carry the earlier `git_integration` → `its 4 tests already run in group "git_integration"`.
4. Mixed: 2 excluded + 3 earlier → the mixed message with both counts. A
   carrier with both an excluded marker and an earlier marker counts as
   excluded.
5. One carrier selected (no excluded marker, no earlier marker) → `None`.
6. Singular: one excluded carrier → `its 1 test also carries "claude_cli_integration" (excluded)`.
7. Two different excluded markers across the carriers → both names appear,
   quoted, in `excluded` order.

## Checks

- `run_pytest_check(markers=["not integration"], extra_args=["tests/test_toolkit_markers.py"])`
- mypy and ruff.
