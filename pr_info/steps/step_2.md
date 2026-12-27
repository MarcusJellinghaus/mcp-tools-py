# Step 2: unit tests on Windows/3.11 and Linux/3.14

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`):
add the matrix job `unit-tests-platforms` to `.github/workflows/ci.yml`, add one line to
its header comment, and update the two doc lines below. One commit.

## WHERE

- `.github/workflows/ci.yml`: header comment; new job directly after `unit-tests`
- `docs/architecture/architecture.md`: section "CI Pipeline", new bullet after
  **unit-tests** and **integration-tests**
- `CONTRIBUTING.md`: section "PR Review Process", the **Tests:** bullet

## WHAT

New job. Copy the three `uses:` lines (SHA and version comment) from the `unit-tests` job;
don't introduce new action versions.

```yaml
  # Unit tests on Windows and on a newer Python: PR, main push and dispatch.
  # Skipped with lowest-deps: old minimums may have no packages for 3.14.
  # Separate job: a matrix in unit-tests would change its required-check name.
  unit-tests-platforms:
    runs-on: ${{ matrix.os }}
    if: (github.event_name != 'push' || github.ref == 'refs/heads/main') && !inputs.lowest-deps
    strategy:
      fail-fast: false
      matrix:
        include:
          - {name: "unit-tests-windows", os: "windows-latest", python: "3.11"}
          - {name: "unit-tests-py314", os: "ubuntu-latest", python: "3.14"}
    name: ${{ matrix.name }}
    steps:
      - uses: actions/checkout@<pinned SHA> # <version>

      - name: Install uv
        uses: astral-sh/setup-uv@<pinned SHA> # <version>
        with:
          enable-cache: false

      - name: Set up Python ${{ matrix.python }}
        uses: actions/setup-python@<pinned SHA> # <version>
        with:
          python-version: ${{ matrix.python }}

      - name: Install dependencies
        run: uv pip install --system ".[dev]"

      - name: Run unit-tests
        run: pytest -rs -m "not integration"
```

Header comment, one new line after the event lines:

```yaml
# Unit tests also run on Windows (3.11) and Linux with Python 3.14: PR, main push, dispatch.
```

Docs:

- `architecture.md`, new bullet:
  `- **unit-tests-windows** and **unit-tests-py314** (PR, main push, dispatch; skipped with lowest-deps): unit tests on Windows/3.11 and Linux/3.14, no coverage`
- `CONTRIBUTING.md`, Tests bullet: `unit and integration tests.` →
  `unit and integration tests; unit tests also on Windows and Python 3.14.`

## HOW

- Python versions are quoted strings (`"3.14"`, `"3.11"`), so YAML doesn't read them as numbers.
- The marker filter uses double quotes: it works in PowerShell and bash.
- No `shell:` setting, no `--cov`, no upload step (nothing named `coverage-data-*`), no
  startup-budget test.
- Existing jobs stay unchanged; `coverage` keeps `needs: [unit-tests, integration-tests]`.

## ALGORITHM

```
if event is PR, main push or dispatch, and lowest-deps is not true:
  for each row (windows/3.11, ubuntu/3.14), independently:
    checkout, install uv, install Python <row.python>
    uv pip install --system ".[dev]"
    pytest -rs -m "not integration"
```

## DATA

Matrix rows: `{name, os, python}`; `name` becomes the check name.

## TESTS

- Test files: none (CI configuration only). The job itself runs the unit suite; the first CI
  run of the PR checks it (see "After the steps" in the summary).
- Slow or integration tests: none.
