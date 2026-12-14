# Step 1: ruff selects PLE/PLW; fix the PLW2901 hits; pylint W0603 owned by ruff

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`) as one commit.
Enable ruff `PLE`/`PLW`, disable pylint `W0603`, and rename the two loop variables, all in the same commit.

## WHERE

- `pyproject.toml`: `[tool.ruff.lint] select` and `[tool.pylint.messages_control] disable`
- `src/mcp_tools_py/code_checker_mypy/parsers.py`: `parse_mypy_json_output`, loop at line ~25
- `src/mcp_tools_py/code_checker_pytest/report_extras.py`: the `-r` value resolver, loop at line ~84

## WHAT

1. In `select`, replace these four lines:
   ```toml
       # PLW1510 only: the PL prefix would re-enable pylint's disabled R category (PLR09xx).
       "PLW1510",
       # PLE2502 bidirectional-unicode: covers bandit B613 (trojansource), which has no S port.
       "PLE2502",
   ```
   with:
   ```toml
       # PLE and PLW: ruff takes over pylint's E/W checks while developing, because
       # pylint runs only in CI (mcp_coder#1860).
       # Not PL as a whole: PL would also enable PLR, pylint's refactor
       # category, which is off here (mcp_coder#1163).
       # PLE includes PLE2502 bidirectional-unicode: covers bandit B613 (trojansource), which has no S port.
       "PLE",
       "PLW",
   ```
2. In pylint `disable`, directly after the `"W0611", ...` line, add:
   ```toml
       "W0603",   # global-statement — owned by ruff PLW0603
   ```
3. `parsers.py`: change
   ```python
   for line_num, line in enumerate(output.splitlines(), 1):
       line = line.strip()
   ```
   to
   ```python
   for line_num, raw_line in enumerate(output.splitlines(), 1):
       line = raw_line.strip()
   ```
   The rest of the loop body keeps using `line`.
4. `report_extras.py`: change
   ```python
   for char in value:
       char = char.lower() if char in "FS" else char
   ```
   to
   ```python
   for letter in value:
       char = letter.lower() if letter in "FS" else letter
   ```
   The rest of the loop body keeps using `char`. Leave the later `for char in _RESETS` generator and the `for char in value[last_reset + 1 :]` loop unchanged; neither reassigns `char`.

## HOW

No imports, decorators or signatures change. Behaviour is identical.

## ALGORITHM

None; config edits and renames only.

## DATA

No return values or data structures change.

## Tests

No new tests (no behaviour change). The existing tests cover both functions:
`tests/test_code_checker_mypy/test_parsers.py` and `tests/test_code_checker_pytest/test_report_extras.py`.

## Done when

- ruff over `src`, `tests` and `tools` (CI lints all three; pass `target_directories=["src", "tests", "tools"]`) reports no findings with the project config.
- The project's required checks pass.
- If ruff reports `PLE`/`PLW` hits other than the two above, fix each on its merits (refactor, or `# noqa: <code>  # <reason>`). If a hit can't be fixed without changing behaviour, write one line to `pr_info/.blocked.txt` and stop.
