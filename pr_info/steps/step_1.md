# Step 1 — `.importlinter`: exhaustive layer contract and toolkit ban

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`.
> Change only `.importlinter`. Make lint-imports pass on the real code, run the
> project's required checks, and make one commit.

## WHERE

- `.importlinter` (only this file)

## WHAT

1. Replace the body of `[importlinter:contract:layers]` with the block below
   (keep `name` and `type`). Layer names are relative to the container; the
   existing two `|` lines lose their `mcp_tools_py.` prefixes, order unchanged.

```ini
[importlinter:contract:layers]
name = Layered Architecture
type = layers
exhaustive = true
containers =
    mcp_tools_py
layers =
    __main__
    main
    server
    toolkit
    toolkit_pytest
    toolkit_checks
    toolkit_summaries
    checker_tools | refactoring | utility_tools | inspect_library | formatter | library_search
    code_checker_pytest | code_checker_pylint | code_checker_mypy | code_checker_ruff | code_checker_bandit | code_checker_vulture | code_checker_tach | code_checker_lint_imports | code_checker_deptry
    utils
    log_utils
```

2. Add a new contract directly after the layer contract:

```ini
[importlinter:contract:server-toolkit-separation]
name = main and server do not import the toolkit
type = forbidden
source_modules =
    mcp_tools_py.main
    mcp_tools_py.server
forbidden_modules =
    mcp_tools_py.toolkit
    mcp_tools_py.toolkit_checks
    mcp_tools_py.toolkit_pytest
    mcp_tools_py.toolkit_summaries
```

All other contracts stay untouched.

## HOW

- `exhaustive = true` makes lint-imports fail when a direct child of
  `mcp_tools_py` is in no layer; `__init__` is the container and is not listed.
- The layer order already blocks toolkit → `server`/`main`; the `forbidden`
  contract blocks the other direction, which layers allow.

## ALGORITHM

```
edit layer contract -> add exhaustive + containers, relative names, new layers
append forbidden contract after it
run lint-imports
if it fails: fix only config typos; if it still fails, write one line to
  pr_info/.blocked.txt and stop
```

## DATA

None (INI config only).

## TESTS

- No test files written or changed; the issue requires lint-imports to pass on
  the real code.
- Slow/integration tests exercising this step: none.
