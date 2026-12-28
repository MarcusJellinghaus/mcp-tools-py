# Step 2: Typed run result and `is_collection_error` in `verdict.py`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_2.md`). Write the tests first, then the code. Commit once
when the checks pass.

## WHERE

- `src/mcp_tools_py/code_checker_pytest/verdict.py` — add types and function
- `src/mcp_tools_py/toolkit_pytest.py` — delete `_is_collection_error` and
  `_COLLECTION_INTERRUPTED`, import `is_collection_error` from `verdict`
- `tests/test_code_checker_pytest/test_verdict.py` — new tests

## WHAT

In `verdict.py` (imports: `PytestReport` from `models` is already there):

```python
class FailureKind(StrEnum):
    """Why a pytest run gave no usable report."""
    TIMEOUT = "timeout"
    NO_TESTS = "no_tests"
    ERROR = "error"


@dataclass(frozen=True)
class RunFailure:
    kind: FailureKind
    message: str
    stderr: str | None = None
    marker_error: str | None = None
    skip_report: PytestReport | None = None


@dataclass(frozen=True)
class PytestRun:
    verdict: RunVerdict
    exit_code: int | None
    report: PytestReport | None = None
    failure: RunFailure | None = None
    test_paths_note: str | None = None
    workers_note: str | None = None
    workers_serial: bool = False


# pytest: "Interrupted: N error(s) during collection"
_COLLECTION_INTERRUPTED = "during collection"


def is_collection_error(report: PytestReport, verdict: RunVerdict) -> bool:
    """True when an ERROR verdict was caused by collection errors. ..."""
```

Docstrings: field meanings as in the summary. `PytestRun`'s docstring states
that exactly one of `report` and `failure` is set and that `verdict.exit_code`
is 0 on a failure while `exit_code` holds pytest's real code. Move the
docstring of `_is_collection_error` unchanged, plus one sentence: it is true
for every ERROR verdict with exit code 1, so a caller asking whether only
collectors failed must also check that a collector failed.

In `toolkit_pytest.py`: replace the call `_is_collection_error(report, verdict)`
by `is_collection_error(report, verdict)`; delete the function and the
constant there.

## HOW

`is_collection_error` body moves unchanged. No other caller changes in this
step; the new dataclasses are not used by `src` yet.

## ALGORITHM

```
if verdict.status is not ERROR: return False
if verdict.exit_code == 1: return True
output = report.error_context.error_message if report.error_context else ""
return verdict.exit_code == 2 and _COLLECTION_INTERRUPTED in output
```

## DATA

`FailureKind` values are the strings `"timeout"`, `"no_tests"`, `"error"`
(`"timeout"` and `"error"` are logged as `error_type` in step 4; NO_TESTS
writes no error record).

## TESTS

`tests/test_code_checker_pytest/test_verdict.py`, new tests:

- `is_collection_error`: ERROR + exit 1 → True; ERROR + exit 2 with
  "Interrupted: 1 error during collection" in `error_context.error_message` →
  True; ERROR + exit 2 with "KeyboardInterrupt" → False; ERROR + exit 3 →
  False; FAILED + exit 1 → False.
- `PytestRun(verdict, None)`: `report`, `failure`, both notes are None,
  `workers_serial` is False; `RunFailure(FailureKind.TIMEOUT, "m")` has
  `stderr`, `marker_error`, `skip_report` None.

Existing toolkit tests for collection errors (`tests/test_toolkit_test.py`)
keep passing unchanged.

Slow or integration tests exercising this step: none.
