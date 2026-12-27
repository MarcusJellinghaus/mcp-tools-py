# Step 2 — `subprocess_isolation` contract and architecture docs

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`.
> Add the import-linter contract and update `docs/architecture/architecture.md`
> to match. This step is one commit. Step 1 must be done first.

## Precondition

No module in `src/mcp_tools_py` imports `subprocess` (step 1 removed the last
one). If the new contract still finds an import, write one line to
`pr_info/.blocked.txt` naming the importing module, and stop.

## WHERE

- `.importlinter`: append a new contract section at the end
- `docs/architecture/architecture.md`: the "Architecture Enforcement" paragraph that
  counts the `.importlinter` contracts, and the "Dependency Rules" list

## WHAT

```ini
[importlinter:contract:subprocess_isolation]
name = Subprocess Library Isolation
type = forbidden
source_modules =
    mcp_tools_py
forbidden_modules =
    subprocess
broken_contract_guidance =
    Start programs through mcp_tools_py.utils.subprocess_runner (execute_command),
    not the subprocess module.
```

- No `ignore_imports`.
- `include_external_packages = True` is already set in `[importlinter]`, so the
  contract can see the stdlib module `subprocess`.
- The installed import-linter supports `broken_contract_guidance` on
  `forbidden` contracts.

## HOW

- `docs/architecture/architecture.md`, "Architecture Enforcement":
  - Count the contracts that are in `.importlinter` now. #366 may have added
    some, so don't assume four.
  - Update the number word in "`.importlinter` holds N contracts".
  - Add `subprocess_isolation` to the list, e.g. "`subprocess_isolation`, which
    lets only `utils/subprocess_runner.py` (via mcp-coder-utils) start programs:
    no module in `mcp_tools_py` imports `subprocess`".
- `docs/architecture/architecture.md`, "Dependency Rules": add one bullet:
  "`subprocess` may not be imported anywhere in `mcp_tools_py`; programs start
  through `utils/subprocess_runner.py` (`subprocess_isolation` contract in
  `.importlinter`)".

## ALGORITHM

None (configuration and docs).

## DATA

None.

## TESTS

- No new tests: the issue decides against a separate test for the contract.
  The import-linter check is the test.
- Slow or integration tests: none.
