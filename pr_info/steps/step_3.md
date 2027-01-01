# Step 3: `tools/` in the checks, `--strict` removed

See [summary.md](./summary.md).

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_3.md` and implement
> step 3 only. Keep the changes minimal. Run the project's checks. Do not edit
> `pr_info/TASK_TRACKER.md` beyond ticking your own tasks.

## WHERE / WHAT

1. `pyproject.toml`, `[tool.mcp-tools-py]`: add
   `script-directories = ["tools"]`.
2. `.github/workflows/ci.yml`, push-checks matrix:
   - mypy: `mypy --version && mypy src tests tools && mypy --platform win32 src tests tools`
   - pylint: `pylint --version && pylint --jobs 0 ./src ./tests ./tools`
3. `CONTRIBUTING.md`:
   - mypy command: `mypy src tests tools`
   - pylint command: `pylint ./src ./tests ./tools`

`.github/workflows/upstream-mypy-check.yml` stays as it is. `strict = true` is
already in `[tool.mypy]`.

## HOW / ALGORITHM / DATA

Configuration only. No functions, no new data.

## TESTS

- None to write: `script-directories` is covered by
  `tests/test_script_directories.py`.
- Slow/integration: none.
- mypy and pylint are expected to be clean on `tools`. This step adds `tools` to
  pylint, so run pylint on `tools` here.
