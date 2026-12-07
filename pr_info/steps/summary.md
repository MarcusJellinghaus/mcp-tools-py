# Summary — #315 test@unattended: one pytest invocation per marker group

## Goal

`test@unattended` today runs every non-excluded test in **one** pytest invocation under
one timeout (`_LONG_TEST_TIMEOUT`, 1800 s, unless `[tool.mcp-tools-py]` overrides it).
On mcp_coder's Jenkins agents that run no longer fits; a timeout returns `error` with no
report and no hint which part was slow.

After this change `test@unattended` runs several pytest invocations, one after the other,
each with the full resolved timeout:

1. **`unit`** — `not <every registered *integration marker>` + every
   `UNATTENDED_EXCLUDED_MARKERS` entry (kept even when the project doesn't register them).
2. **One group per registered marker ending in `integration` that is not excluded**, in the
   order `pytest --markers` lists them. Filter: `<marker>` + excluded entries +
   `not <marker>` for every earlier marker group, so a test with two markers runs once.

Every invocation keeps `-o strict_markers=false`. `test@quick`, `test@standard`,
`test@full` and `prompt_fragments()["check_instructions.unattended"]` are unchanged.

## Behaviour

| Situation | Result |
|-----------|--------|
| Marker list unreadable (`_registered_markers` returns a string) | `error`, nothing run |
| A group selects no tests | that group `skipped`, run continues |
| A group errors or times out | whole action `error`; later groups not run, listed as `Not run: …`; earlier groups' lines and findings kept; the failed group's full error text ends the summary |
| Otherwise | worst status wins: `findings` > `ok` > `skipped`; all groups skipped → `skipped` |

- Findings: union over the groups, de-duplicated by `Finding.key` (first wins). Keys
  unchanged (test nodeid, collector nodeid, `pytest|collection|xdist`). `fix_text` is
  built once from the union via `_result_from_findings`.
- Summary: test-paths note once, then one line per group —
  `<name>: <N> tests, <outcome>[, <collectors failed count>], <seconds> s[, <workers note>]`
  (tests count omitted when the group has no report and was not skipped, e.g. a timeout;
  outcome from the verdict: `timed out` for a timed-out group, `ok (not verified)` for a
  SUSPICIOUS one, else the status) — then `Not run: …`, then the failed group's error text.
- Logging (INFO, logger `mcp_tools_py.toolkit_pytest`): the group plan once at the start,
  then each group's line as it finishes.
- `check_code_with_pytest` returns a new key `timed_out` (present on every return); the
  toolkit uses it instead of matching message text.

## Architectural / design changes

- **New module `src/mcp_tools_py/toolkit_pytest.py`** — the pytest side of the toolkit's
  `test` action, below `toolkit.py`:
  - moved unchanged from `toolkit.py` (needed because `toolkit.py` is at 749 of 750
    allowed lines): `_FAILED_OUTCOMES`, `_XDIST_KEY`, `_COLLECTION_INTERRUPTED`,
    `_test_failure_summary`, `_collector_findings`, `_is_collection_error`;
  - `pytest_action_result(result)` — today's verdict → `ActionResult` mapping, extracted
    verbatim from `_run_test` (no notes, no coverage `raw`);
  - `unattended_groups(registered, excluded)` — pure group plan;
  - `run_unattended(context, groups, extra_args)` — the group loop, logging and merge.
- **Dependency direction:** `toolkit` → `toolkit_pytest` → `toolkit_checks`; never the
  reverse, so no cycle. `UNATTENDED_EXCLUDED_MARKERS` and `_STRICT_MARKERS_OFF` stay in
  `toolkit.py` (their single home; tests import them from there) and are passed in as
  arguments.
- **Reuse, no new merge machinery:** status and `fix_text` come from the existing
  `_result_from_findings` (error → `error`, findings → `findings`, else `ok`); only the
  all-skipped case needs its own branch. `_merge` is deliberately not used (it joins
  summaries and splits the `fix_text` budget per part).
- **`toolkit_pytest` imports `mcp_coder_utils` directly** (like `toolkit` and
  `toolkit_checks`), so it is added to `ignore_imports` of the
  `mcp_coder_utils_isolation` contract in `.importlinter`. `tach.toml` lists no toolkit
  module and needs no change.
- No new dataclass, no callable injection: `run_unattended` calls
  `check_code_with_pytest` itself and reads the result dict.

## Files

Created:
- `src/mcp_tools_py/toolkit_pytest.py`
- `tests/test_toolkit_unattended.py`
- `pr_info/steps/summary.md`, `pr_info/steps/step_1.md` … `step_4.md`

Modified:
- `src/mcp_tools_py/code_checker_pytest/runners.py` — `timed_out` key
- `src/mcp_tools_py/toolkit.py` — helpers moved out, `pytest_action_result` used,
  unattended branch delegates to `run_unattended`
- `.importlinter` — `mcp_tools_py.toolkit_pytest -> mcp_coder_utils` ignore line
- `docs/architecture/architecture.md` — `toolkit_pytest` named beside `toolkit` /
  `toolkit_checks` in the `mcp_coder_utils` rule
- `docs/pyproject-configuration.md` — worst-case timeout row for `test@unattended`
- `docs/upgrade-notes.md` — behaviour-change entry
- `tests/test_code_checker_pytest/test_runners.py` — `timed_out` assertions
- `tests/test_toolkit_test.py` — unattended tests patch `_registered_markers` and the new
  `check_code_with_pytest` location

## Steps

1. `check_code_with_pytest` returns `timed_out`.
2. Move the pytest result helpers into `toolkit_pytest.py` and extract
   `pytest_action_result` — no behaviour change.
3. `unattended_groups` — pure group plan.
4. `run_unattended` + wiring into `_run_test`, tests and docs.
