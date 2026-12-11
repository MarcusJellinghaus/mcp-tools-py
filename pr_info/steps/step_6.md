# Step 6 — Docs

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_6.md`
> only. Docs only, so there are no new tests. Run the full unit suite once
> (`run_pytest_check(markers=["not integration"])`), plus mypy, ruff and
> `run_format_code`, then commit this step as one commit.

## WHERE / WHAT

1. `docs/architecture/architecture.md`, the `utils/target_scripts/probe.py`
   bullet (around line 179): add a sibling bullet for
   `utils/target_scripts/collect_markers.py`. It is the one diagnostic
   collection of `test@unattended` and `verify("test")`, and writes each
   collected test's marker names as JSON. It is run by path under the target
   interpreter and imports only the stdlib and pytest.
2. `docs/upgrade-notes.md`: add a new top entry in the style of the existing
   ones, `## Toolkit test@unattended: one WARNING for an empty marker group (#328)`:
   - an empty integration group logs one WARNING naming the reason (no test
     uses the marker / excluded / already ran / both counts), and the reason is
     appended to its summary line;
   - an empty `unit` group logs only its INFO line;
   - an exit-5 pytest run no longer logs ERROR/WARNING/ERROR from the runner,
     at every depth;
   - `run_pytest_check`'s own `ERROR: Pytest execution failed` is unchanged;
   - `verify("test")` adds `marker:<name>` warning rows, which costs one
     whole-suite collection when integration markers are registered.
3. `docs/pyproject-configuration.md`, the timeout-table row for
   `toolkit test@unattended`: add "plus, when an integration group selects no
   tests, one diagnostic `--collect-only` run under `pytest-timeout`".

Do not edit `pr_info/TASK_TRACKER.md`.

## Checks

- Full unit suite once. If something fails, fix it and re-run only the failed
  tests.
- mypy and ruff.
