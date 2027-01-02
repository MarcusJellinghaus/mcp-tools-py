# Step 4: `sanitize_extra_args`

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_4.md`, then implement
> step 4 only. Write the test first. This is a refactoring: behaviour must not
> change.

## WHERE

- `src/mcp_tools_py/code_checker_pytest/utils.py`
- `src/mcp_tools_py/code_checker_pytest/models.py`

## WHAT

```python
def _detect_path_args(positionals: list[str], project_dir: str) -> tuple[list[str], list[str]]:
    """Returns (path_args, notes)."""

# SanitizedArgs: remove the has_path_args field
@property
def has_path_args(self) -> bool:
    return bool(self.path_args)
```

## ALGORITHM

```
for arg in positionals:
    absolute -> "ignored" note, continue
    if file part (before "::") exists in project_dir: collect, "detected" note
    elif arg looks like a path: "not found" note
```

The two branches for an existing path are merged into one.

## HOW

- The helper is only called when `project_dir` is non-empty.
- The `-s` note stays before the path notes.
- Update the `sanitize_extra_args` docstring: it no longer says `has_path_args`
  "is set to `True`".

## DATA

`SanitizedArgs` with the same values; `has_path_args` is derived from `path_args`.

## TESTS

`tests/test_code_checker_pytest/test_extra_args.py`: add a test that
`SanitizedArgs(cleaned_args=[], verbosity=2, notes=[], path_args=["tests"])`
has `has_path_args` true. The existing tests cover the detection.

Integration: `tests/test_code_checker_pytest/test_integration_extra_args.py`.
