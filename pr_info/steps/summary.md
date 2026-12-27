# Summary — #366: Add the toolkit modules to the architecture rules

## Goal

`toolkit.py`, `toolkit_checks.py`, `toolkit_pytest.py` and `toolkit_summaries.py`
(more than 2,000 lines, the package's entry point for mcp-coder via
`mcp_coder.toolkits`) are not covered by the layer rules of `.importlinter` or by
`tach.toml`. `__main__` is missing from both, `log_utils` from the import-linter
layer contract. Both tools pass anyway, so nothing checks these modules' layers.

After this change every direct child module of `mcp_tools_py` is in both
configs, and a module that is missing makes both tools fail.

## Architectural / design changes

| Rule | Before | After |
|------|--------|-------|
| import-linter layer contract | lists modules by full name; toolkit, `__main__`, `log_utils` absent | `exhaustive = true`, `containers = mcp_tools_py`, relative names; adds `__main__` (top), the four toolkit layers below `server`, `log_utils` (bottom) |
| `main`/`server` → toolkit | not checked | blocked by a new `forbidden` contract `server-toolkit-separation` |
| toolkit internal order | not checked | `toolkit` → `toolkit_pytest` → `toolkit_checks` → `toolkit_summaries` (separate layers, imports go downward only) |
| tach | toolkit and `__main__` have no entry; unknown modules are ignored | `root_module = "allow"`; toolkit modules in layer `server` with `depends_on`; `__main__` in `entry_point`; `main` depends on `<root>` |
| `.importlinter` contract count | four | five |

New layer order (import-linter):

```
__main__
main
server
toolkit
toolkit_pytest
toolkit_checks
toolkit_summaries
checker_tools | refactoring | utility_tools | inspect_library | formatter | library_search
code_checker_* (nine, independent)
utils
log_utils
```

Why each piece:

- **Layer order alone does not block `main`/`server` → toolkit** (higher layers
  may import lower ones), hence the `forbidden` contract. tach can't block it
  either: it allows every import into a lower layer, listed or not.
- **`exhaustive` + `containers`**: lint-imports fails when a direct child of
  `mcp_tools_py` is not in a layer. With `containers`, layer names must be
  relative; one layer line can't mix `|` and `:`.
- **`root_module = "allow"`**: tach fails on a module with no entry. `"forbid"`
  does not work: `main.py` imports `__version__` from the package, which tach
  counts as `<root>`, so `main` lists `<root>` in `depends_on`. `root_module` and
  the new entries must land in the same commit, otherwise tach fails. Its gap
  (a new module that neither imports from nor is imported by the package) is
  covered by `exhaustive`.

No Python code changes. No behaviour change at runtime.

## Files modified

| File | Change |
|------|--------|
| `.importlinter` | rewrite layer contract; add `server-toolkit-separation` contract (step 1) |
| `tach.toml` | `root_module`, entries for `__main__` and the four toolkit modules, `<root>` for `main` (step 2) |
| `docs/architecture/architecture.md` | Section 5 layer diagram, dependency rules, module overview; "Architecture Enforcement" five contracts (step 3) |
| `docs/architecture/dependencies/readme.md` | "New top-level module" rule names `.importlinter` too (step 3) |

No files or folders are created (besides these plan files). No tests are added:
the issue's test requirement is that lint-imports and tach pass on the real code.

## Steps

1. `.importlinter`: exhaustive layer contract + `forbidden` contract.
2. `tach.toml`: `root_module = "allow"` + missing module entries.
3. Docs.

## Out of scope

- Regenerating `docs/architecture/dependencies/dependency_graph.html` (after merge).
- The `checker/` package restructuring (#135).
