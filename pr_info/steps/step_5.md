# Step 5 — pytest runner returns error details as keys

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md`.
> Write the tests first, then the code. Exception texts and `run_pytest_check`
> output must stay byte-identical. One commit.

## WHERE

- `src/mcp_tools_py/code_checker_pytest/runners.py`
- Tests: `tests/test_code_checker_pytest/test_runners.py`

## WHAT

```python
_DETAIL_ATTR = "pytest_detail"   # the " stderr: … stdout: …" text appended to the message
_STDOUT_ATTR = "pytest_stdout"   # stdout snippet (truncate_stderr), "" when none
_STDERR_ATTR = "pytest_stderr"   # full stderr, "" when none
```

`check_code_with_pytest` return dict gains three keys on **every** return:

| key | success | exception |
|-----|---------|-----------|
| `error_message` | `None` | `str(e).removesuffix(detail)` |
| `stdout` | `None` | stdout snippet or `None` |
| `stderr` | `None` | full stderr or `None` |

## HOW

- In `run_tests`, initialise `detail = stdout_snippet = stderr_text = ""`
  before the inner `try`. Right after `execute_command` returns, compute
  `detail = _build_error_detail(subprocess_result.stdout, subprocess_result.stderr)`
  once and reuse `detail` at every raise site that today calls
  `_build_error_detail(...)` (same inputs → same text). Also keep the stdout
  snippet and the full stderr.
- The existing inner `except Exception as e:` handler, next to `_COMMAND_ATTR`,
  sets the three new attributes.
- `check_code_with_pytest`'s `except` reads them with `getattr(e, …, "")`;
  exceptions raised before the subprocess (e.g. `resolve_test_paths`) have no
  attrs → `error_message == str(e)`.
- Update the `check_code_with_pytest` docstring key list.

## ALGORITHM

```
detail = getattr(e, _DETAIL_ATTR, "")
message = str(e)
error_message = message.removesuffix(detail) if detail else message
stdout = getattr(e, _STDOUT_ATTR, "") or None
stderr = getattr(e, _STDERR_ATTR, "") or None
```

## DATA

Timeout with stderr `"boom\nlast"` → `error_message == "Subprocess timed out after 5 seconds."`,
`stderr == "boom\nlast"`; `verdict.problems[0]` unchanged (still contains the snippets).

## Tests (write first)

Mock `execute_command` (follow the file's existing pattern):
- timeout with stdout/stderr → new keys as above; `verdict.problems` unchanged.
- exit 4 usage error with stderr → `error_message` starts with `"Usage Error:"`
  and contains no `" stderr: "`; `stderr` is the full text.
- success → all three keys present and `None`.
- `resolve_test_paths` raising `ValueError` → `error_message == str(exc)`,
  `stdout`/`stderr` `None`.
