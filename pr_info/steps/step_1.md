# Step 1: coverage session, used by the MCP tool

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_1.md`, then implement
> step 1 only. Write the tests first. This is a refactoring: behaviour must not
> change. Leave `toolkit.py` as it is.

## WHERE

- New: `src/mcp_tools_py/code_checker_pytest/coverage_run.py`
- `src/mcp_tools_py/code_checker_pytest/coverage_store.py`
- `src/mcp_tools_py/checker_tools/pytest_tool.py`
- `docs/architecture/architecture.md` (the `code_checker_pytest` bullet)

## WHAT

`coverage_run.py`:

```python
@dataclass(frozen=True)
class CoverageTarget:
    project_dir: str
    interpreter: str
    test_folder: str | None
    coverage_source: list[str] | None
    sources: list[str]
    env_vars: dict[str, str] | None
    timeout_seconds: int

@dataclass(frozen=True)
class Selection:
    line: str
    identity: str

@dataclass
class CoverageSession:
    args: list[str]          # coverage additions only
    env: dict[str, str]      # coverage additions only
    run: CoverageRun

    def finish(self, report: PytestReport | None, verdict: RunVerdict) -> FinishedRun: ...

@contextmanager
def coverage_session(
    target: CoverageTarget,
    selection: Selection,
    *,
    combine: bool = False,
    keep_temp_files: bool = False,
) -> Iterator[CoverageSession]: ...
```

`coverage_store.FinishedRun` additions:

```python
fail_under: float | None                 # set by finish_coverage_run from run.fail_under

@property
def has_coverage_data(self) -> bool: ...

def digest(self, max_modules: int = 10) -> str | None: ...   # None without data, no notes
```

## ALGORITHM

```
temp_dir = tempfile.mkdtemp(prefix="pytest_cov_")
try:                                   # directly after mkdtemp
    args, env = coverage_args; fail_under = read_fail_under
    run = start_coverage_run(<11 positional args, timeout last>, combine=combine)
    yield CoverageSession(args, env, run)   # never call finish on exit
finally: rmtree unless keep_temp_files

finish: data = read_coverage_report if report is not None else None
        return finish_coverage_run(run, data, report, verdict)
```

## HOW (pytest_tool.py)

- Order stays: `check_named_paths`, `resolve_coverage_source` (error text raised
  as `ToolFailure`), sanitize, `effective_config`, `resolve_timeout`, session.
- `session_context: AbstractContextManager[CoverageSession | None] = nullcontext()`,
  replaced by `coverage_session(...)` when `coverage`. `selection_line` and
  `selection_identity` get the arguments and env **without** coverage additions.
- Inside the `with`: append `session.args` after `sanitized.cleaned_args` and
  `session.env` after `env_vars`; run pytest; set `workers_note` directly after
  the call; then the `effective` adjustment and `session.finish(...)`.
- After it:

```python
if finished is not None:
    digest = finished.digest(max_modules)
    if digest is None:
        digest = no_report_message(finished.outcome["failed_collectors"])
    digest = "\n".join([digest, *finished.notes])
```

- `has_coverage_data` for `run_is_tool_error` comes from the new property.
- Remove `temp_dir`, its `finally`, and the now unused imports (`shutil`,
  `tempfile`, `coverage_args`, `format_coverage_digest`, `read_coverage_report`,
  `read_fail_under`, `CoverageRun`, `finish_coverage_run`, `start_coverage_run`),
  so no old patch target survives.

## DATA

`coverage_session` yields a `CoverageSession`; `finish` returns a `FinishedRun`.

## TESTS

New `tests/test_code_checker_pytest/test_coverage_run.py` (patch
`read_fail_under`, `start_coverage_run` etc. in `coverage_run` as needed):

- `args` / `env` hold the coverage flags and `COVERAGE_FILE`.
- The folder is removed when a step after `mkdtemp` raises and when the body
  raises; it stays with `keep_temp_files=True`.
- Leaving the block does not call `finish_coverage_run`.
- `finish` reads the report only when a pytest report is given.

Extend `tests/test_code_checker_pytest/test_coverage_store.py` for the new
`FinishedRun` members (written first):

- `finish_coverage_run` sets `fail_under` from `run.fail_under`.
- `has_coverage_data` is true with coverage data and false without.
- `digest()` returns `None` without data; with data, its output contains none of
  the run's notes.

Move patch targets:

- `tests/test_server_params.py`, `tests/test_code_checker_pytest/test_output_budget.py`:
  `read_fail_under`, `read_coverage_report` -> `code_checker_pytest.coverage_run`;
  `format_coverage_digest` -> `code_checker_pytest.coverage_store`.
- `tests/test_is_error/test_pytest_rows.py`: `_READ_COVERAGE` -> `coverage_run`.

Integration: `tests/test_pytest_tool_coverage.py`, `tests/test_pytest_tool_combine.py`,
`tests/test_pytest_tool_reuse.py`.
