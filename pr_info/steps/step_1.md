# Step 1: mypy also for the Windows platform

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`):
add a second mypy run with `--platform win32` to the existing `mypy` check in
`.github/workflows/ci.yml`, and update the two doc lines below. One commit.

## WHERE

- `.github/workflows/ci.yml`: job `push-checks`, matrix row `name: "mypy"`
- `docs/architecture/architecture.md`: section "CI Pipeline", the **push-checks** bullet
- `CONTRIBUTING.md`: section "PR Review Process", the **Code:** bullet

## WHAT

No Python functions. Change the `cmd` of the `mypy` row:

```yaml
- {name: "mypy", cmd: "mypy --version && mypy --strict src tests && mypy --strict --platform win32 src tests"}
```

If the current `mypy` row already differs (for example #369 removed `--strict` or added
`tools`), keep its arguments and append `&& mypy <same arguments> --platform win32 <same paths>`.

Docs:

- `architecture.md`, push-checks bullet: `mypy` → `mypy (twice: Linux and --platform win32)`.
- `CONTRIBUTING.md`, Code bullet: `mypy (strict)` → `mypy (strict, also for Windows)`.

## HOW

- The row name stays `mypy`: it is a required-check name.
- Don't touch any other job or row.

## ALGORITHM

```
read the mypy row in push-checks
run2 = run1 with "--platform win32" added
cmd  = "mypy --version && " + run1 + " && " + run2
edit the two doc bullets
```

## DATA

None.

## TESTS

- Test files: none (CI configuration only).
- Precondition: the project's mypy check must be clean on this machine. The development
  machines are Windows, so the local run already checks the `win32` platform. If it reports
  errors, write one line to `pr_info/.blocked.txt` and stop.
- Slow or integration tests: none.
