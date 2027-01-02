# Upgrade Notes

Behaviour changes to check when upgrading. Newest first.

---

## import-linter 2.18 is the minimum (#369)

- The runtime dependency is now `import-linter>=2.18`.
- 2.18 checks overlapping packages in `forbidden` contracts more strictly, so
  your project's contracts may report new findings.

---

## `auto` workers are sized by CPU load on Linux too (#381)

- On Linux, `auto` (the default) now sizes pytest's `-n auto` and pylint's
  `--jobs` (at most 4) by CPU load. This affects every Linux user.
- pylint was serial on Linux: it is now more parallel on a machine that is not
  busy.
- By the [formula](user-config.md#formula), pytest and pylint run serially on 4
  CPUs at any load above 0 %, and on 8 CPUs above 50 %.
- Way back: `pytest_workers = "all"`, and `pylint_workers = 0` for serial
  pylint, both under `[mcp_tools_py]` in `~/.mcp_coder/config.toml`.
- Other systems are not sampled; their reason text is now
  `auto, no CPU sampling on this OS`.

---

## Tools report "could not run" as MCP errors (#360)

- A reply that reports a tool problem — tool missing, timeout, crash,
  unreadable output, wrong configuration, invalid argument, a refactoring not
  carried out, changes only partly applied — now arrives with `isError: true`,
  prefixed by `Error executing tool <name>: `. The texts are otherwise
  unchanged. Findings, failing tests and empty results stay `isError: false`.
  See [Output Conventions](architecture/output-conventions.md#errors-iserror).
- Busy replies (`<tool> is already running in this server …`) are errors.
- `search_library_files` errors are MCP errors, no longer `{"error": …}`.
- Every tool refuses `target_directories` entries that don't exist, an empty
  list, or an empty string (`run_deptry_check`: folders only).
- `coverage_source` with `coverage=True` must name existing folders; package
  names such as `["pkg"]` are refused.
- A `coverage=True` run that passed or used `--collect-only` without coverage
  data is an error; a failing run without data is not.
- `move_module` reports a file it did not move as an error.
- `PythonToolkit` statuses are unchanged. Some `fix_text` gains the "Output was
  cut" hint when only a long line was shortened.
- MCP tool replies within budget whose only cut is one shortened long line now
  also end with their hint (e.g. `PROBLEMS_HINT`, lint-imports'
  `_CONTRACT_HINT`), not only toolkit `fix_text`.

---

## pytest: a failed run is no longer reported as "no tests" (#374)

- `PythonToolkit` `test` reports `skipped` only when pytest found no tests
  (exit 5). A failed run whose output, `pytest.exit` message or project path
  contains "No Tests Found" is now `error`. In `test@unattended`, such a group
  stops the later groups, as every `error` does.
- The error log records "Pytest execution failed" and "Pytest code check
  failed" carry the failure kind in `error_type` (`timeout` or `error`)
  instead of an exception class name. Messages, levels and order are
  unchanged.
- `run_pytest_check` replies are unchanged.

---

## pylint: "could not run" is an error, not "no issues" (#365)

- When pylint could not run — empty stdout (any exit code) or exit-code bit
  32 (usage error) — `run_pylint_check` replies `Pylint analysis failed:
  pylint could not run (exit N): <stderr or stdout, end kept>` instead of "No
  issues found". With no output at all, the text says an argument in
  `extra_args` probably redirected the output (e.g. `--output=FILE`).
- `check@full` changes from `ok` to `error` for repos whose pylint config is
  broken (e.g. `max-line-length = "abc"` or a raising `init-hook` in
  `[tool.pylint]`). Fix the config.
- Runs whose JSON holds findings, including fatal `F0001`/`F0002` and syntax
  errors (`E0001`), and clean runs with `--fail-under` are unchanged.

---

## Toolkit verify: `target directories` item (#352)

- New verify item `target directories` for actions `None` and `check` (not
  `format` or `test`): the folders the checks cover and the Python files
  outside them, found with git.
- `ok` normally; `warning` when no configured source folder exists but Python
  files lie outside; `error` when no folder resolves. Without git, only the
  folders are named.
- Check runs, check summaries and the MCP tools are unchanged. See
  [Project Configuration](pyproject-configuration.md#target-directory-auto-detection).

---

## `check_instructions`: fast tests plus relevant integration tests while working (#323)

While working, the fragment now asks for the fast (unit) tests of the changed
modules, with the project's fast-test filter, plus the slow or integration tests
relevant to the change. It says not to run other slow or integration tests.
"The full unit suite" becomes "the full fast (unit) suite".
`check_instructions.unattended`, `fix.check` and `fix.test` are unchanged.

---

## pytest config read from pytest.toml and [tool.pytest]; INI files flagged (#346)

- `testpaths` is read from `pytest.toml` / `.pytest.toml` and from
  `[tool.pytest]` in `pyproject.toml`; `addopts` and `markers` also from
  `pytest.toml` / `.pytest.toml`. The file that wins follows pytest's
  precedence order.
- A string `testpaths` in `[tool.pytest.ini_options]` is split like pytest
  does (was: ignored, `tests` ran).
- An INI file that wins (`pytest.ini`, `.pytest.ini`, `tox.ini [pytest]`,
  `setup.cfg [tool:pytest]`) gives the verify item `pytest config` (`error`,
  actions `None` and `test`) and a message on every test run: the `tests`
  fallback run and explicit-path runs alike. Before, `pyproject.toml` won over
  a `pytest.ini` alongside it.
- Move the config into `pyproject.toml` (recommended) or `pytest.toml`. See
  [Project Configuration](pyproject-configuration.md#which-tests-run_pytest_check-runs).

---

## Toolkit test@unattended: excluded markers configurable per project (#344)

`external-markers` in `[tool.mcp-coder.toolkit.mcp-tools-py]` replaces the
list of pytest markers `test@unattended` excludes; `check_instructions.unattended`
follows it. Unset, the built-in list applies unchanged, so mcp_coder needs no
setting. An invalid value makes `test@unattended` return `error`. New verify
item `external-markers`: an `error` for an invalid value, and from
`verify("test")` a `warning` naming listed markers the project does not
register. See
[Project Configuration](pyproject-configuration.md#toolmcp-codertoolkitmcp-tools-py-external-markers--testunattended-exclusions).

---

## Toolkit check depths: `quick` and `standard` run mypy + ruff (#335)

`check@quick` now runs mypy and ruff (was mypy); `check@standard` runs mypy
and ruff (was mypy and pylint). `check@full` is unchanged and is now the only
depth that runs pylint. With mcp-coder's default bindings the per-task check
(`implement_task`), the final gate (`implement_final`) and both rebase
bindings now fail on ruff findings, and the final gate and rebase no longer
fail on pylint findings — pylint runs in each repo's CI and at `check@full`.
`llm_permissions["check"]` follows the depths: `quick` and `standard` grant
`run_mypy_check` and `run_ruff_check`, so rebase sessions get
`run_ruff_check` instead of `run_pylint_check`.

The toolkit's ruff run never writes files (`--no-fix --no-fix-only`, even
with `[tool.ruff] fix = true`), and a ruff exit code 2 (e.g. a broken ruff
config) is an `error` with ruff's stderr, no longer "no issues".

A repo whose code is not ruff-clean under its own `[tool.ruff]` config fails
its gate after upgrading. ruff runs from mcp-tools-py's environment
(`ruff>=0.16.8`); keep the ruff version pinned in a repo's CI compatible, or
newly stable rules can make the gate and CI disagree.

---

## Toolkit error summaries name the tool and the timeout setting (#330)

Every `check@*` and `test@*` error summary, and every `test@*` skipped
summary, is one line and names its tool. Details — mypy's cache and command
lines, pytest's `Command:` line and output snippets, problem lists — move to
`raw`. A timeout reads `<tool> timed out after N s (<source>)`, naming the
`[tool.mcp-tools-py]` key that set the limit and the default. `test@*` error
and skipped summaries put the headline first and the notes (workers, test
paths, unattended group lines) after it, joined by `"; "`; at
`test@unattended` the failing group's line is replaced by
`pytest (group <name>) …`, so error and skipped runs no longer have one line
per group (#315). Advice meant for MCP tool calls (`Retry with a larger
timeout_seconds`, `-k` in `extra_args`, `-n 0`, `Pass … explicitly.`) no
longer appears in toolkit summaries. The direct MCP tools are unchanged.

```
check@standard: mypy found no issues.; pylint timed out after 300 s (pylint-timeout = 300 in pyproject.toml [tool.mcp-tools-py]; check default 600 s)
```

---

## pylint runs in parallel on Windows, sized by CPU load (#333)

On Windows, `run_pylint_check` and `check@full` now pass a load-sized `--jobs`
(up to 4) by default, for every user. `pylint_workers = 0` in
`~/.mcp_coder/config.toml` restores serial runs. Every pylint reply gets a
`workers:` line, also on other operating systems, where pylint stays serial by
default. An explicit `--jobs` in `extra_args` or `jobs` in `[tool.pylint.*]` of
`pyproject.toml` is left alone. New verify item `pylint_workers`. See
[User Configuration](user-config.md#pylint_workers).

---

## Toolkit test@unattended: one WARNING for an empty marker group (#328)

An integration marker group of `test@unattended` that selects no tests now
logs one WARNING naming the reason: no test uses the marker, its tests also
carry an excluded marker, they already ran in an earlier group, or both counts.
The reason is also appended to the group's summary line. An empty `unit` group
logs only its INFO line. A pytest run that selects no tests (exit 5) no longer
logs ERROR/WARNING/ERROR from the pytest runner, at every depth;
`run_pytest_check`'s own `ERROR: Pytest execution failed` is unchanged.
`verify("test")` adds one `marker:<name>` warning row per empty integration
group, which costs one whole-suite `--collect-only` run when integration
markers are registered.

---

## `check_instructions` no longer asks for pylint per change (#321)

The toolkit's `check_instructions` fragment now asks for mypy, ruff and pytest
after each change: the tests of the changed modules while working (relative
test-file paths in `extra_args`), the full unit suite once before finishing.
pylint runs only when a check gate or CI reports a pylint finding, or when the
issue or the user asks for it. The "at full depth, also run the other
checkers" sentence is gone; those checkers stay in `check@full`.
`check_instructions.unattended`, `fix.check`, `fix.test` and `llm_permissions`
are unchanged.

---

## Tools run in parallel; a second call of a busy tool gets a busy reply (#317)

Tool calls no longer queue behind each other: each runs in a worker thread, so
a quick `run_ruff_check` returns while `run_pytest_check` is still running.
Calls of the same tool — or of the same group (`project-writes`:
`run_format_code`, `run_ruff_fix`, `move_symbol`, `move_module`,
`rename_symbol`; `jedi`: `list_symbols`, `find_references`) — still run one at
a time. A call that would have queued behind a running one now waits at most
10 s, then returns `<tool> is already running in this server (started … ago);
retry when it finishes.` instead of waiting. `get_library_source`,
`search_library_files` and `sleep` are never locked.

---

## Toolkit test@unattended runs one pytest invocation per marker group (#315)

The toolkit's `test@unattended` no longer runs every test in one pytest
invocation. It runs a `unit` group (every registered `*integration` marker
deselected), then one group per registered `*integration` marker that is not
excluded, in `pytest --markers` order; a test with two markers runs once. Each
group gets the full pytest timeout. A group that errors or times out stops the
run: the action is `error`, later groups are listed as `Not run: …`, and
earlier groups' findings are kept. The summary has one line per group with its
test count, outcome and duration. `test@quick`, `test@standard`, `test@full`
and `check_instructions.unattended` are unchanged. See
[Keys name programs, not MCP tools](pyproject-configuration.md#keys-name-programs-not-mcp-tools)
for the worst-case time.

---

## `run_pytest_check` sizes `-n auto` by CPU load on Windows (#298)

On Windows, the default `-n auto` is now load-sized: `[mcp_tools_py]
pytest_workers` in `~/.mcp_coder/config.toml` defaults to `"auto"`, which
starts `floor(0.5 × logical cores × (1 − CPU load))` workers, or runs serially
below 2. Runs with `-n auto` get a new `workers:` line in the reply, on every
OS. A numeric `-n N` and runs without `-n` are unchanged. Set
`pytest_workers = "all"` for the old behaviour. See
[User Configuration](user-config.md).

---

## `search_library_files` structured output is unwrapped (#107)

The tool's structured output (`structuredContent`, and its `outputSchema`) is
now the result dict itself, not `{"result": {...}}`. Clients that read
`["result"]` must read the keys (`scope_root`, `error`, the search fields)
directly. No other tool's output schema changed.

---

## `run_pytest_check` runs `testpaths` (#58)

`--test-folder` now defaults to unset. Without it, and without a path in
`extra_args`, `run_pytest_check` and the toolkit's `test` action run the
existing entries of `[tool.pytest.ini_options] testpaths`, falling back to
`tests`. Projects whose `testpaths` differs from `tests/` now run those folders.
Set `--test-folder` to keep the old behaviour. See
[Which tests `run_pytest_check` runs](pyproject-configuration.md#which-tests-run_pytest_check-runs).

---

## Toolkit interface for mcp-coder (#245)

`src/mcp_tools_py/toolkit.py` adds `PythonToolkit`, registered under the
`mcp_coder.toolkits` entry-point group as `mcp-tools-py`. It implements the
`Toolkit` contract from `mcp-coder-utils` (`mcp_coder_utils.toolkit`),
letting mcp-coder drive `format`/`check`/`test` actions through structured
`ActionResult`s instead of parsing MCP tool prose. `mcp-coder-utils` remains
an unpinned dependency in `pyproject.toml` for now (tracked as a separate
follow-up).

No existing MCP tool or CLI behaviour changes; this is a new, additive
entry point.

---

## `run_format_code`: ruff support, formatters from the tool env (#235)

### The first `run_format_code` after upgrading may reformat

black and isort now run from mcp-tools-py's own environment (the tool env), like
ruff, bandit, vulture, tach and lint-imports, instead of from the environment
`--python-executable` names. If the tool env's black or isort version differs from
the one your project env had, the first run reformats code that was already
formatted. Commit that diff on its own.

Each formatter step now starts its output with the formatter version it ran, so
later drift is visible rather than mysterious.

### Breaking changes

| Change | Remedy |
|--------|--------|
| `run_format_code` without `steps` errors when `pyproject.toml` has neither `[tool.black]` nor `[tool.ruff.format]` — common for repos running black at its defaults | Add `[tool.black]` (even empty), or set `[tool.mcp-tools-py] formatter = "black"` |
| `steps=[]` is an error; it used to mean the defaults | Omit `steps` for the default, or name the steps |
| `DEFAULT_STEPS` is no longer exported from `mcp_tools_py.formatter` | Call `resolve_steps(project_root)` |

See [formatter selection](pyproject-configuration.md#toolmcp-tools-py-formatter--formatter-selection)
for the new `ruff` steps and how the formatter is chosen.

### Known limitation: console scripts are found only next to the tool-env interpreter

A console script is looked up only in the tool-env interpreter's own script
directory, with no `PATH` fallback. That already applied to ruff, bandit, vulture,
tach and lint-imports; it now applies to black and isort. Setups whose scripts live
elsewhere (`pip install --user`, some conda layouts) report black or isort as not
available where `python -m` used to work.

### Keep CI's black and isort compatible

A project whose CI runs its own pinned black or isort (e.g. `black --check`) should
keep version ranges compatible with mcp-tools-py's. Otherwise agent formatting and
CI disagree on every commit.
