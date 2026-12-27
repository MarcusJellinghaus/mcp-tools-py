# Step 2 — `tach.toml`: fail on missing modules, add the missing entries

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`.
> Change only `tach.toml`. Make tach pass on the real code, run the project's
> required checks, and make one commit. `root_module` and the new entries must
> be in the same commit.

## WHERE

- `tach.toml` (only this file)

## WHAT

1. Add a top-level key with the others at the top of the file (before any
   `[[layers]]` table):

```toml
root_module = "allow"
```

2. Add `<root>` to the existing `mcp_tools_py.main` entry. Do not add other
   entries there.

```toml
[[modules]]
path = "mcp_tools_py.main"
layer = "entry_point"
depends_on = [
    { path = "<root>" },
    { path = "mcp_tools_py.server" }
]
```

3. Add these entries (e.g. next to `mcp_tools_py.server` / `mcp_tools_py.main`):

```toml
[[modules]]
path = "mcp_tools_py.__main__"
layer = "entry_point"
depends_on = [
    { path = "mcp_tools_py.main" }
]

[[modules]]
path = "mcp_tools_py.toolkit"
layer = "server"
depends_on = [
    { path = "mcp_tools_py.code_checker_pytest" },
    { path = "mcp_tools_py.formatter" },
    { path = "mcp_tools_py.toolkit_checks" },
    { path = "mcp_tools_py.toolkit_pytest" },
    { path = "mcp_tools_py.toolkit_summaries" },
    { path = "mcp_tools_py.utils" }
]

[[modules]]
path = "mcp_tools_py.toolkit_pytest"
layer = "server"
depends_on = [
    { path = "mcp_tools_py.code_checker_pytest" },
    { path = "mcp_tools_py.toolkit_checks" },
    { path = "mcp_tools_py.toolkit_summaries" },
    { path = "mcp_tools_py.utils" }
]

[[modules]]
path = "mcp_tools_py.toolkit_checks"
layer = "server"
depends_on = [
    { path = "mcp_tools_py.code_checker_bandit" },
    { path = "mcp_tools_py.code_checker_deptry" },
    { path = "mcp_tools_py.code_checker_lint_imports" },
    { path = "mcp_tools_py.code_checker_mypy" },
    { path = "mcp_tools_py.code_checker_pylint" },
    { path = "mcp_tools_py.code_checker_ruff" },
    { path = "mcp_tools_py.code_checker_tach" },
    { path = "mcp_tools_py.code_checker_vulture" },
    { path = "mcp_tools_py.toolkit_summaries" },
    { path = "mcp_tools_py.utils" }
]

[[modules]]
path = "mcp_tools_py.toolkit_summaries"
layer = "server"
depends_on = [
    { path = "mcp_tools_py.utils" }
]
```

These lists are the modules' current first-party imports (`mcp_coder_utils`
is external and not listed). If tach reports an import missing from a list,
add exactly that path.

## HOW

- `root_module = "allow"` makes tach fail on a module without an entry. It must
  be `"allow"`, not `"forbid"`: `main.py` imports `__version__` from the
  package, which tach counts as `<root>`.
- The toolkit modules share the `server` layer with `server`, so imports among
  them need `depends_on`. tach does not block `server` → toolkit; the
  `forbidden` contract from step 1 does.

## ALGORITHM

```
add root_module = "allow" at top level
add <root> to main's depends_on
add entries for __main__ and the four toolkit modules
run tach
if it fails only on an unlisted real import: add that path and rerun
if it still fails: write one line to pr_info/.blocked.txt and stop
```

## DATA

None (TOML config only).

## TESTS

- No test files written or changed; the issue requires tach to pass on the
  real code.
- Slow/integration tests exercising this step: none.
