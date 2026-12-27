# Step 3 — Docs: layers, rules, module overview, contract count

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md`.
> Change only the two doc files below so they match the `.importlinter` and
> `tach.toml` from steps 1 and 2. Run the project's required checks and make
> one commit.

## WHERE

- `docs/architecture/architecture.md`
- `docs/architecture/dependencies/readme.md`

## WHAT

### `architecture.md`, Section 5 "Layer Architecture" diagram

Keep the four boxes (tach's four layers). Change two boxes, keeping the box
width and right border aligned:

```
│  Entry Point Layer                                  │
│  ├── mcp_tools_py.__main__                          │
│  └── mcp_tools_py.main                              │
├─────────────────────────────────────────────────────┤
│  Server Layer                                       │
│  ├── mcp_tools_py.server                            │
│  └── Toolkit: toolkit, toolkit_pytest,              │
│      toolkit_checks, toolkit_summaries              │
```

### `architecture.md`, "Dependency Rules"

Add one bullet after "Each layer may only depend on layers below it":

- `main` and `server` never import the toolkit (`server-toolkit-separation`
  contract); import-linter puts the toolkit below `server`, in the order
  `toolkit` → `toolkit_pytest` → `toolkit_checks` → `toolkit_summaries`, each
  importing only downward. tach keeps the toolkit in the server layer.

### `architecture.md`, "Module Overview"

Add two bullets, no more:

- after `main.py`: **`__main__.py`** — `python -m mcp_tools_py`; calls `main.main`
- after `server.py`: **`toolkit*.py`** — the toolkit mcp-coder loads through the
  `mcp_coder.toolkits` entry point: `toolkit` (actions and verify), `toolkit_pytest`
  (test runs), `toolkit_checks` (the other checkers), `toolkit_summaries`
  (shared summary helpers); built on the `code_checker_*` packages, never
  imported by `server` or `main`

Check the role words against each module's docstring and adjust them if they
differ.

### `architecture.md`, "Architecture Enforcement"

- "holds four contracts" → "holds five contracts".
- Describe the layer contract as exhaustive (every direct child module of
  `mcp_tools_py` must be in a layer), and add the new contract to the list:
  "`server-toolkit-separation`, which keeps `main` and `server` free of imports
  from the four toolkit modules".
- Add one sentence: tach's `root_module = "allow"` makes tach fail on a module
  without an entry in `tach.toml`.

### `dependencies/readme.md`, "When to Add New Rules"

Change the "New top-level module" bullet to:

- **New top-level module** → add to `tach.toml` with layer and `depends_on`,
  and to the `layers` contract in `.importlinter`; both tools fail until it is
  in both

## HOW

Text edits only; no links or headings change.

## ALGORITHM

None.

## DATA

None.

## TESTS

- No test files written or changed (docs only).
- Slow/integration tests exercising this step: none.
