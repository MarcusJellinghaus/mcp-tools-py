# Step 2: CI: pylint runs on every push with `--jobs 0`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`) as one commit.
Only `.github/workflows/ci.yml` changes.

## WHERE

`.github/workflows/ci.yml`: the header comment, `push-checks` matrix, `pr-checks` matrix.

## WHAT

1. Header lines 4–5: replace
   ```yaml
   #   Feature push  → first-line checks + tests: fast, catch most errors early.
   #   Pull request  → backup checks + tests: slow, or redundant with earlier gates.
   ```
   with
   ```yaml
   #   Feature push  → first-line checks + tests: catch most errors early.
   #   Pull request  → backup checks + tests: rarely triggered, or redundant with earlier gates.
   ```
   Don't add mcp_coder's `lowest-deps` header lines; this repo has no such dispatch input.
2. In `pr-checks`, delete the line
   ```yaml
             - {name: "pylint", cmd: "pylint --version && pylint ./src ./tests"}  # configuration via pyproject.toml
   ```
   `pr-checks` then holds `tach` and `deptry`.
3. In `push-checks`, append after the `vulture` entry, as the last entry:
   ```yaml
             - {name: "pylint", cmd: "pylint --version && pylint --jobs 0 ./src ./tests"}  # configuration via pyproject.toml; --jobs 0: runners aren't shared
   ```
   No `install:` key (the matrix default `.[dev]` applies). Job name stays `pylint`.

## HOW

The matrix `name:` becomes the job name, so the `pylint` required-check name is unchanged. The `push-checks` job condition (`github.event_name != 'pull_request'`) makes it run on every push, including `main`, and on dispatch.

## ALGORITHM

None.

## DATA

None.

## Tests

None; no test pins the `ci.yml` layout. Check that the YAML stays valid: same indentation as the neighbouring matrix entries, one flow mapping per line.

## Done when

- `pylint` appears once in `ci.yml`, in `push-checks`, with `--jobs 0`.
- The header matches the text above.
- The project's required checks pass.
