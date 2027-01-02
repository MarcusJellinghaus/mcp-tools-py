# Step 2: the toolkit uses the coverage session

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_2.md`, then implement
> step 2 only. Update the tests first. This is a refactoring: behaviour must not
> change.

## WHERE

`src/mcp_tools_py/toolkit.py`, function `_run_test`.

## WHAT

No new functions. `_run_test(context, depth, excluded) -> ActionResult` keeps
its signature.

## HOW

- `session_context: AbstractContextManager[CoverageSession | None] = nullcontext()`;
  at `full` it becomes `coverage_session(CoverageTarget(...), Selection(...),
  keep_temp_files=context.keep_temp_files)`.
- `resolve_coverage_source(project_dir, None, hint=False)` stays in the caller,
  before the timeout is resolved, which is before the session opens.
- `coverage_source=None`, `env_vars=None` for the target;
  `effective_config(project_dir, markers, [], None)` as today, passed on to the
  runner. Other depths pass `effective=None`.
- Remove the `try/finally` and the unused imports (`shutil`, `tempfile`,
  `coverage_args`, `format_coverage_digest`, `read_coverage_report`,
  `read_fail_under`, `CoverageRun`, `finish_coverage_run`, `start_coverage_run`).
  `FinishedRun` stays only if still used in an annotation.

## ALGORITHM

```
with session_context as session:
    run = check_code_with_pytest(extra_args=session.args or None, env_vars=session.env or None)
    finished = session.finish(run.report, run.verdict) if session else None
if finished and status in ("ok", "findings"):
    digest = finished.digest()
    if digest is not None: raw = "\n".join([digest, *finished.notes])
# no no_report_message and no notes without data; error/skipped hide the digest
```

## DATA

Returns the same `ActionResult` as before.

## TESTS

- `tests/test_toolkit_test.py`: the `finish_coverage_run` mock that asserts "not
  called" follows to `code_checker_pytest.coverage_run.finish_coverage_run`.
- Delete the four `patch(..., return_value=None)` mocks of `finish_coverage_run`
  (one in `test_toolkit_test.py`, two in `test_toolkit_test_errors.py`, one in
  `test_toolkit_workers.py`). The real function then returns a real
  `FinishedRun` against the temporary project.
- `test_toolkit_test_errors.py`: patch `start_coverage_run` in `coverage_run`;
  the assertion on the last positional argument (timeout 1800) stays.
- `test_toolkit_saved_coverage.py`:
  - patch `read_coverage_report` in `coverage_run`;
  - replace `test_malformed_timeout_leaves_no_temp_dir` by
    `test_failed_setup_leaves_no_temp_dir`: make
    `coverage_run.start_coverage_run` raise `ValueError` instead of writing a
    malformed timeout, and wrap `coverage_run.tempfile.mkdtemp`.

Integration: `tests/test_toolkit_saved_coverage.py`.
