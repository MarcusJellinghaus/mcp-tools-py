# Summary — #331: check@full: lint-imports BROKEN/ERROR report maps to ok when `[Info: …]` lines come first

## Problem

`toolkit_checks._run_lint_imports` reads the report's first non-empty line as its state header:

```python
header = next((line for line in report.splitlines() if line.strip()), "")
```

`run_lint_imports_check_impl` (`code_checker_lint_imports/runners.py`) can put zero or more
`[Info: …]` lines before that header. When it does, two things go wrong:

- **Missed failures:** a BROKEN or ERROR report becomes `ok`.
- **False positives:** an info line containing `BROKEN` or `ERROR` in a path turns a PASSED
  report into `findings` or `error`.

In a flat-layout project the cwd info line (`_cwd_info_line`) appears on every run, so every
`check@full` is affected there.

## Design change

There is no architectural change. The fix makes the toolkit mapping follow the runner's
documented contract: "zero or more `[Info: ...]` lines come first, then the state header".

- **Header rule:** the state header is the first non-empty line that does **not** start with
  `[Info:`. The rule must be a fixed prefix, because info lines carry absolute paths and package
  names, so a wider substring test would still be fooled.
- **Mapping:** unchanged once the right header is found. BROKEN → `findings`, ERROR → `error`,
  anything else → `ok`.
- **Info lines in the result:** unchanged. The full report, info lines included, still goes into
  the BROKEN finding's `message` / `fix_text` and into the ERROR `summary`. The shape of the ERROR
  summary belongs to #330.
- `bound_text` keeps the head of a long line, so a truncated info line still starts with
  `[Info:`.
- No other code parses the header. The MCP tool returns the report string as-is.

## Files modified

| File | Change |
|------|--------|
| `src/mcp_tools_py/toolkit_checks.py` | `_run_lint_imports`: the header generator skips lines starting with `[Info:` |
| `tests/test_toolkit_check.py` | Adds the `_CWD_INFO` template constant and one parametrized test in `TestRunCheckFull` |

No files or folders are created, apart from these planning files.

## Steps

1. `step_1.md`: write the parametrized test (it fails for the info + BROKEN / ERROR / path
   cases), then add the `[Info:` skip to the header generator. This is one commit.
