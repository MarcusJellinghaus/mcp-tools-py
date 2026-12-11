# Step 4 — `run_unattended`: one WARNING per empty integration group

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md`
> only. TDD: write the tests first, then change the code. Run mypy, ruff and
> the pytest files named below, then `run_format_code`, then commit this step
> as one commit.

## WHERE

- `src/mcp_tools_py/toolkit_pytest.py`: `run_unattended`.
- `src/mcp_tools_py/toolkit.py`: the call in `_run_test` passes
  `UNATTENDED_EXCLUDED_MARKERS`.
- `tests/test_toolkit_unattended.py`.

## WHAT

```python
def run_unattended(
    context: ToolContext,
    groups: list[tuple[str, list[str]]],
    extra_args: list[str],
    excluded: list[str],
) -> ActionResult:
```

Update the docstring to say that an empty integration group gets one WARNING
naming the reason (one diagnostic collection for all empty groups), appended to
its summary line, and that an empty `unit` group gets none.

`toolkit.py` `_run_test`:
`run_unattended(context, groups, _STRICT_MARKERS_OFF, UNATTENDED_EXCLUDED_MARKERS)`.

## ALGORITHM (after the group loop, before building `summary`)

```
empty = [i for i, s in enumerate(statuses) if s == "skipped" and groups[i][0] != "unit"]
if empty:
    names = [n for n, _ in groups[1:]]
    marks = collect_marks(context, names, extra_args)
    for i in empty:
        name = groups[i][0]
        reason = diagnose_group(name, names[:names.index(name)], excluded, marks) if isinstance(marks, dict) else None
        message = reason or f'pytest marker "{name}": no tests selected (reason unknown: {marks if isinstance(marks, str) else "the diagnostic collection selects tests"})'
        logger.warning(message); lines[i] += f" - {message}"
```

The INFO group lines logged inside the loop stay unchanged. The status logic
is unchanged, so the group stays `skipped`.

## DATA

The return type is unchanged. The summary line of an empty group reads
`integration: 0 tests, skipped, 0.4 s - pytest marker "integration": no tests selected - …`.

## Tests (write first), in `tests/test_toolkit_unattended.py`

- Extend `_run(tmp_path, registered, results, marks=None)` so it also patches
  `"mcp_tools_py.toolkit_pytest.collect_marks"` with
  `return_value=marks if marks is not None else {}`, and returns the mock as
  well, or expose it in another way that is simple to assert on.
- Existing tests must keep passing. `_skipped()` results now trigger the
  patched collection.

New `class TestEmptyGroupWarning`:

1. Empty `integration` group with marks where both carriers also carry
   `claude_cli_integration` → exactly one WARNING record from
   `mcp_tools_py.toolkit_pytest`, with the issue's message. There are no ERROR
   records from any logger, `result.status == "ok"`, and the `integration:`
   summary line ends with the message.
2. Empty `unit` group (unit skipped, integration passed) → no WARNING record,
   and `collect_marks` is not called.
3. Two empty integration groups → `collect_marks` is called once, and there
   are two WARNING records.
4. `collect_marks` returns `"could not collect the tests' markers: boom"` →
   one WARNING containing `no tests selected (reason unknown: could not collect the tests' markers: boom)`.
5. Every group skipped → `result.status == "skipped"`, as before.

Extend `TestRunUnattendedRealRun.test_two_marker_test_runs_once`: the
`git_integration:` line contains `already run in group "integration"`. This
uses a real collection. Also add `caplog` and `monkeypatch` fixtures. Call
`monkeypatch.delenv("PYTEST_SUBPROCESS_DEPTH", raising=False)` first, so
`run_tests` doesn't log its "Detected nested pytest execution" WARNING once per
group run under the MCP pytest runner. Capture with
`caplog.at_level(logging.WARNING)` (root logger, so every logger is covered),
and assert exactly one WARNING record from `mcp_tools_py.toolkit_pytest` and no
record at level ERROR or above from any logger. This covers the issue's
end-to-end acceptance criterion with the real runner.

Also run `tests/test_toolkit_test.py` and `tests/test_toolkit_workers.py`. If
an unattended test there now hits a real collection on an empty integration
group and fails or slows down, patch `collect_marks` in that test.

## Checks

- `run_pytest_check(markers=["not integration"], extra_args=["tests/test_toolkit_unattended.py", "tests/test_toolkit_test.py", "tests/test_toolkit_workers.py", "tests/test_toolkit_markers.py"])`
- mypy and ruff.
