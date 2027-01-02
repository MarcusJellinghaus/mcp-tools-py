# Project Configuration via `pyproject.toml`

The checked project's `pyproject.toml` drives several parts of this server: the
`[tool.mcp-tools-py]` section it owns itself (timeouts, `formatter`,
`script-directories`), the toolkit's own section
`[tool.mcp-coder.toolkit.mcp-tools-py]` (`external-markers`), the sections the
checkers read for themselves (`[tool.pylint]`, `[tool.mypy]`), and the keys it
reads to auto-detect target directories.

---

## `[tool.mcp-tools-py]` — subprocess timeouts

```toml
[tool.mcp-tools-py]
check-timeout = 300
mypy-timeout = 600
pytest-timeout = 900
```

Configuration is opt-in. Without it, every program gets the built-in default:
120 seconds, or 300 for pytest.

### Precedence

```
tool argument  →  <tool>-timeout  →  check-timeout  →  --check-timeout  →  built-in
```

`check-timeout` applies to every program; a `<tool>-timeout` key overrides it for
that one program. The `--check-timeout` CLI option is server-wide — there are no
per-tool CLI flags, so a per-project value always wins over it.

In toolkit summaries (`check@*`, `test@*`) a timeout names the key that won,
if any, then the default — `check default 600 s` for mypy and
pylint, `default 120 s` for the other check tools, `test default 1800 s` or
`pytest default 300 s` for pytest — so the reader knows which key to raise.

### Per-tool keys

`mypy-timeout`, `pylint-timeout`, `pytest-timeout`, `deptry-timeout`, `ruff-timeout`,
`bandit-timeout`, `vulture-timeout`, `tach-timeout`, `lint-imports-timeout`,
`black-timeout`, `isort-timeout`. Unknown keys in the section are ignored.

### Keys name programs, not MCP tools

A key bounds **one run of one program**, so a single tool call can spend more than
one budget:

| Tool call | Worst case |
|-----------|------------|
| `run_format_code` | `isort-timeout` + `black-timeout` for the black steps; 3 × `ruff-timeout` for the ruff steps (`ruff_imports` is a pre-check run then the apply run, `ruff_format` one run) |
| `run_ruff_fix` | 2 × `ruff-timeout` (a pre-check run, then the apply run) |
| `run_pytest_check` | 3 × `pytest-timeout` + up to 2 × the 30 s probe timeout. pytest itself uses one; the other two are the coverage merge's `coverage combine --keep` and `coverage json`, which run only with `combine_with_previous=True`, saved earlier runs that each have a data file, and no mismatch discarding them (never from the toolkit). A plain coverage run writes its JSON through pytest-cov, so only pytest uses `pytest-timeout`. The probes are the environment probe on the first call and the `fail_under` read of each coverage run |
| toolkit `test@unattended` | (1 + number of registered `*integration` markers not excluded) × `pytest-timeout`, one pytest run per marker group, plus one `pytest --markers` read under `pytest-timeout`, plus, when an integration group selects no tests, one diagnostic `--collect-only` run under `pytest-timeout`. Without `pytest-timeout` or `check-timeout` each run gets the toolkit's 1800 s default |

### Values

Positive integers only. `0` and negative values are rejected with a clear error.
`0 = disabled` is deliberately unsupported: an unbounded subprocess in an MCP
server is an unrecoverable hang — nothing else will reap it and the tool call
simply never returns. Use a large value to approximate "never".

A malformed `pyproject.toml` now fails every tool call, including
`run_tach_check` and `run_lint_imports_check`, which read no project
configuration before this setting existed.

### Per-call overrides

- `run_mypy_check`, `run_pytest_check` and `run_deptry_check` accept
  `timeout_seconds`, which outranks everything above.
- `move_symbol` accepts it too; it only overrides the server's
  `--refactoring-timeout`, and no `[tool.mcp-tools-py]` key applies.
- The other tools do not accept it.

### Caveats

**Name collision.** `pytest-timeout` is also the name of a well-known PyPI plugin.
There is no TOML clash — that plugin reads `[tool.pytest.ini_options] timeout` —
but the similarity is worth knowing.

**Not a guarantee.** The effective limit is `min(server timeout, harness timeout)`:
a calling agent's watchdog can cut a tool call short regardless of this setting.

---

## `[tool.mcp-tools-py] formatter` — formatter selection

When `run_format_code` is called without `steps`, it picks the formatter from
`pyproject.toml`:

```toml
[tool.mcp-tools-py]
formatter = "ruff"   # or "black"
```

| Formatter | Steps, in order |
|-----------|-----------------|
| `"black"` | `isort`, `black` |
| `"ruff"` | `ruff_imports` (`ruff check --select I --fix`), `ruff_format` |

The key wins when present. Without it, the formatter is detected from the tables
the project already has:

- `[tool.ruff.format]` present and `[tool.black]` absent → ruff
- `[tool.black]` present and `[tool.ruff.format]` absent → black
- both present, or neither → error naming the key and the file

**Migrating to ruff:** add `[tool.ruff.format]`, even if empty, and remove
`[tool.black]`. The empty table is the signal; detection deliberately does not
look at anything else. Alternatively set the key.

Passing `steps` explicitly bypasses selection. `steps=[]` is an error.

---

## `[tool.mcp-tools-py] script-directories` — extra code folders

Folders with code that is neither a package nor a test, such as `tools/` or
`scripts/`, are not found by auto-detection. List them here:

```toml
[tool.mcp-tools-py]
script-directories = ["tools"]
```

Without `target_directories`, each tool covers these folders:

| Kind | Declared in | formatter, ruff check / fix | pylint, mypy | vulture, bandit | deptry, coverage | pytest |
|---|---|---|---|---|---|---|
| Source | `[tool.setuptools.packages.find] where` | ✓ | ✓ | ✓ | ✓ | – |
| Tests | `testpaths` in the pytest config: `[tool.pytest]` / `[tool.pytest.ini_options]` in `pyproject.toml`, or `[pytest]` in `pytest.toml` | ✓ | ✓ | ✓ | – | ✓ |
| Scripts | `[tool.mcp-tools-py] script-directories` | ✓ | ✓ | – | – | – |

This applies to the MCP tools and to the toolkit alike (the `format` action and
the ruff, pylint and mypy `check` runners). Folders are passed in the order
source, tests, scripts.

### Lookup

- An explicit `target_directories` wins: it is used as given and the key is not
  read, so even an invalid value is ignored.
- A missing key or `[]` changes nothing.

### Entries

- Relative folder names only, inside the project.
- Not allowed: files, globs, absolute paths, drive- or root-prefixed paths
  (`C:tools`, `/tools`, `\tools`), `..`, `""` and `.`.
- Entries are normalised: `./tools/` becomes `tools`.

### Errors

The value must be a list of strings. Beyond that, each of these is an error that
names the key, and the tool runs nothing:

- a listed folder does not exist;
- two entries overlap (equal, or one inside the other);
- an entry overlaps an existing source or test folder. The flat layout
  (`where = ["."]`) always overlaps, because `.` contains every folder.

```
Error resolving target directories: [tool.mcp-tools-py] script-directories: folder 'src/tools' overlaps source/test folder 'src'; 'src' already covers it
```

vulture and bandit validate the key too, so they report the same errors, but they
never get the script folders.

### Caveats

**Duplicate module names.** Overlapping auto-detected folders no longer cause
`Duplicate module named ...`, but mypy can still report it when files in separate
folders without `__init__.py` share a name (two `setup_env.py`, say). Resolving
that is a `[tool.mypy]` concern; see
[Import resolution](#import-resolution-is-yours-too--and-it-fails-loudly).

**Older versions.** mcp-tools-py versions without this key ignore it silently.

---

## `[tool.mcp-coder.toolkit.mcp-tools-py] external-markers` — test@unattended exclusions

```toml
[tool.mcp-coder.toolkit.mcp-tools-py]
external-markers = ["mssql_integration"]
```

Read by the mcp-coder toolkit only: `test@unattended`, `verify("test")` and
`check_instructions.unattended`. The MCP tools ignore it.

### Value

- Unset → the built-in list: `claude_cli_integration`, `copilot_cli_integration`,
  `langchain_integration`, `llm_integration`, `jenkins_integration`,
  `install_integration`.
- Set → replaces the built-in list, never extends it.
- `[]` → excludes nothing.

Entries are bare marker names — `"mssql_integration"`, not
`"not mssql_integration"`. Each becomes a `not <name>` filter on every
`test@unattended` group.

### Errors

Not a list, a non-string entry, `""`, or anything other than a plain identifier
(`"a or b"`, a Python keyword such as `not`) is an error naming the key:

- `test@unattended` returns `error` and runs no tests;
- `verify` reports an `error` item named `external-markers`;
- `check_instructions.unattended` is empty.

Every other action and depth ignores the key.

### Typo guard

With the key set, `verify("test")` warns, in an `external-markers` item, about
listed names the project does not register. A misspelt name filters nothing, so
the group it was meant to exclude would run.

### Groups

`test@unattended` forms its groups only from registered `*integration` markers;
listed names are pure filters and never add a group.

`test@quick` is unaffected: it excludes every registered `*integration` marker.
A listed marker whose name does not end in `integration` (e.g. `performance`)
still runs at `test@quick`.

**Older versions.** mcp-tools-py versions without this key ignore it.

---

## How pylint reads `pyproject.toml`

When the MCP tool invokes pylint (via `python -m pylint`), pylint automatically
reads `pyproject.toml` from the project directory. This means your
`[tool.pylint.messages_control]` settings take effect without any extra
configuration in the MCP tool itself.

**The MCP tool passes pylint output through cleanly** — it applies no
post-filtering and adds no hidden `--disable` flags. `pyproject.toml` is the
single source of truth for which messages pylint reports.

---

## Replicating the old ERROR / FATAL default

Previous versions of this tool suppressed all warnings, conventions, and
refactoring messages automatically. To replicate that behaviour in your own
project, add this section to `pyproject.toml`:

```toml
[tool.pylint.messages_control]
disable = ["W", "C", "R"]
```

This disables all messages in the Warning (`W`), Convention (`C`), and
Refactor (`R`) categories, leaving only Error (`E`) and Fatal (`F`) messages
visible — the same set the old default produced.

---

## Finer-grained code control

If you want to disable specific codes rather than entire categories, list them
explicitly. The following codes were previously suppressed by the tool's
hardcoded defaults:

```toml
[tool.pylint.messages_control]
disable = [
    "C0114",  # missing-module-docstring
    "C0116",  # missing-function-docstring
    "C0301",  # line-too-long
    "C0303",  # trailing-whitespace
    "C0305",  # trailing-newlines
    "W0311",  # bad-indentation
    "W0611",  # unused-import
    "W1514",  # unspecified-encoding
]
```

Mix and match to suit your project's standards.

---

## How mypy reads `pyproject.toml`

When the MCP tool invokes mypy (via `python -m mypy`), the project directory is
mypy's working directory, so mypy finds `pyproject.toml` by itself. In each
directory mypy looks for `mypy.ini`, `.mypy.ini`, `pyproject.toml` and
`setup.cfg`, in that order. `pyproject.toml` and `setup.cfg` are skipped when
they carry no mypy section; a `mypy.ini` or `.mypy.ini` without a `[mypy]`
section instead ends discovery outright, warning `No [mypy] section in config
file` and looking no further. Otherwise the search continues: from mypy 1.15
onwards it repeats in the parent directory, stopping at a directory that
contains `.git` or `.hg` or at the filesystem root, while mypy 1.13 and 1.14
skip that upward walk; every version then falls back to the user-level configs:
`$XDG_CONFIG_HOME/mypy/config` when that variable is set, then
`~/.config/mypy/config`, then `~/.mypy.ini`. Because the walk's stop condition
is a repository root, a project directory that is itself the repository root —
the usual case — never reads a parent directory's config; a project nested
inside a larger repository does, on mypy 1.15 and later.

**The MCP tool adds only output-formatting flags** — no strictness, no import
resolution, no per-module settings of its own — unless you pass one of its
optional parameters (`follow_imports`, `cache_dir`, `disable_error_codes`), each
of which sends the corresponding flag for that one call. Otherwise `[tool.mypy]`
is the single source of truth for the flag set mypy runs with.

> **There is no floor.** The server never makes checking stricter than the
> project asks for, so a project with no `[tool.mypy]` section of its own is left
> with whatever config discovery turns up. That fails in two opposite ways.
>
> - **Nothing in scope — a silent pass.** Mypy runs at its own defaults, which do
>   not check the body of an unannotated function at all. The run reports
>   "passed" having verified very little.
> - **A config outside the project in scope — unexpected errors.** From mypy 1.15
>   a parent directory's config applies; at every version the user-level
>   `~/.config/mypy/config`, else `~/.mypy.ini`, applies. A project nested inside
>   a strict repository is checked at that strictness and reports errors it never
>   asked for.
>
> Neither case names the config it used, so the output cannot tell you which one
> you got. If you want a known flag set, put it in this project's own
> `[tool.mypy]`.

### Replicating the old strict default

Earlier versions of this tool passed a hardcoded strictness set on every run. To
get that checking back, put it in your `pyproject.toml`:

```toml
[tool.mypy]
strict = true
warn_unreachable = true
```

### Import resolution is yours too — and it fails loudly

`mypy_path`, `namespace_packages` and `explicit_package_bases` are no longer
supplied either. Unlike the silent pass above, you will notice, in one of two
quite different ways:

- **`import-not-found` / `import-untyped` errors.** Mypy runs and checks your
  code, but reports every import it could not resolve.
- **`Duplicate module named ...`, exit code 2.** Any two files under the targeted
  roots that resolve to the same module name trigger it — `__init__.py` in both
  roots does not prevent it. The build fails before checking anything, so the run
  reports an error rather than a type result. Overlapping auto-detected target
  folders no longer cause it; same-named files in separate folders without
  `__init__.py` still do.

A `src/` layout typically needs:

```toml
[tool.mypy]
mypy_path = "src"
namespace_packages = true
explicit_package_bases = true
```

### Sharing mypy's cache

Mypy discards its incremental cache whenever a cache-affecting option changes, so
a run with a different flag set pays for a full cold rebuild. The flags this
server sends on **every** call leave the cache alone; the three optional ones do
not:

| Flag | Sent | Effect on the cache |
|------|------|---------------------|
| `--output json` | every call | None |
| `--no-color-output` | every call | None |
| `--show-column-numbers` | every call | None |
| `--show-error-codes` | every call (already mypy's default; kept for explicitness) | None |
| `--cache-dir` | when `cache_dir` is passed | Sends the run to a different cache directory |
| `--follow-imports` | when `follow_imports` is passed | Invalidates the cache |
| `--disable-error-code` | when `disable_error_codes` is passed | Invalidates the cache |

So by default — no `cache_dir`, no `follow_imports`, no `disable_error_codes` —
a tool run and a plain `mypy` run in your shell share one cache.

**Passing `follow_imports` or `disable_error_codes` invalidates it.** Both are in
mypy's set of cache-affecting options, so a call that supplies either invalidates
the cache against every run that does not supply the same value — alternating
between the two costs a cold rebuild each way. Use them for one-off narrowing,
not routinely; put the lasting choice in `[tool.mypy]` instead.

**Passing `cache_dir` bypasses it.** The option is not in mypy's cache-affecting
set, so nothing is invalidated — but the run reads and writes a cache of its own,
so it neither benefits from nor warms the one your shell runs use.

**`MYPY_CACHE_DIR` in your environment beats `[tool.mypy] cache_dir`.** The
server passes it through to mypy untouched: an ambient value is a deliberate
choice, and honouring it keeps tool runs in the same cache as your shell runs.
Only the `cache_dir` argument overrides it.

`MYPY_NUM_WORKERS` is the one mypy environment variable the server does remove
before running. A non-zero value forces mypy's native parser, which is
cache-affecting, so an ambient value would split the cache with nothing on the
command line naming the cause.

The mypy version, the installed plugins and the interpreter are part of the cache
key too. Warming the cache from a different virtualenv fails just as silently as
warming it with the wrong flags.

### Local scripts and CI

Any flag on the command line beats the config file, so a script or CI job still
passing `--strict` re-splits the cache against every other run — including the one
the MCP tool makes. Collapse them to plain `mypy src tests` and let `[tool.mypy]`
decide.

---

## One-off pylint overrides with `extra_args`

To suppress a specific code for a single run without changing `pyproject.toml`,
pass `extra_args` to the MCP tool:

```python
run_pylint_check(extra_args=["--disable=W0611"])
```

Multiple flags are supported:

```python
run_pylint_check(extra_args=["--disable=W0611,C0114", "--max-line-length=120"])
```

`extra_args` values are appended directly to the pylint CLI command, so any
valid pylint option works here.

---

## Target directory auto-detection

When `target_directories` is omitted (or `None`), pylint, mypy, ruff, bandit,
vulture and `run_format_code` auto-detect which directories to analyze from
`pyproject.toml` and the pytest config:

| Setting | Key | Fallback |
|---------|---------------------|----------|
| Source dirs | `[tool.setuptools.packages.find] where` | `["src"]` |
| Test dirs | `testpaths` in the pytest config: `[tool.pytest]` / `[tool.pytest.ini_options]` in `pyproject.toml`, or `[pytest]` in `pytest.toml` | `["tests"]` |
| Script dirs (formatter, ruff, pylint and mypy only) | `[tool.mcp-tools-py] script-directories` | none |

Example `pyproject.toml` that would auto-detect `["src"]` and `["tests"]`:

```toml
[tool.setuptools.packages.find]
where = ["src"]

[tool.pytest.ini_options]
testpaths = ["tests"]
```

Only source and test directories that actually exist on disk are included. If
none of the resolved directories exist, an error is returned; existing script
folders alone are enough to avoid it. See
[`script-directories`](#toolmcp-tools-py-script-directories--extra-code-folders)
for the script-folder rules.

Python files outside the source, test and script folders are not checked;
mypy sees them only when a checked file imports them. The toolkit's `verify`
(actions `None` and `check`) has a `target directories` item that names the
covered folders and the Python files outside them. The files come from git:
tracked files plus untracked files not ignored, skipping dotted folders and
virtual environments (folders holding `pyvenv.cfg`).

```
src, tests; 5 Python files outside: tools/ (4), vulture_whitelist.py
```

The item is `warning` when no configured source folder exists but Python files
lie outside, and `error` when no folder resolves. Without git it names only
the folders. To cover the files, name their folders in
`[tool.setuptools.packages.find] where`, list them in `script-directories`, or
move the code.

For mypy and bandit, a folder already covered by another one in the list is
dropped (`where = ["."]` plus `tests` gives `["."]`): the covering folder is
kept, of equal folders the first, and the order is kept. For mypy a dot-folder
below the covering one (`.tests` under `.`) is kept, because mypy skips
dot-folders when it walks a folder; bandit does not, so for bandit it is dropped
too. Without this, mypy stops with `Duplicate module named ...` and
bandit reports the same findings twice. The other tools get the full list, and
an explicit `target_directories` is used as given. Flat layouts may want
`[tool.mypy] exclude = ['^build/']`: mypy skips `.venv`, but not `build/`.

Pass an explicit `target_directories` list to override auto-detection.

---

## Which tests `run_pytest_check` runs

Without a path from the caller, `run_pytest_check` picks the tests in this order:

1. A path in `extra_args`: only that path runs.
2. `--test-folder` set on the server command line: that folder runs.
3. Non-empty `testpaths` in the pytest config: every entry that exists runs.
   Glob entries such as `"pkgs/*/tests"` are expanded.
4. Otherwise `tests`. When `testpaths` is set but no entry exists, or its
   value can't be used (see the types below), the reply starts with a note
   saying so.

The pytest config is the first file found in pytest's order (files are never
merged): `pytest.toml` > `.pytest.toml` > (`pytest.ini` / `.pytest.ini`) >
`pyproject.toml` > (`tox.ini` / `setup.cfg`).

- `[tool.pytest]` in `pyproject.toml` and `[pytest]` in `pytest.toml` need
  `testpaths` as a list of strings.
- `[tool.pytest.ini_options]` also accepts a string, split like pytest does.

Put pytest config in `pyproject.toml` (recommended) or `pytest.toml`:

```toml
# pytest.toml
[pytest]
testpaths = ["tests"]
```

An INI file that wins (`pytest.ini`, `.pytest.ini`, `tox.ini [pytest]`,
`setup.cfg [tool:pytest]`) is not read. Runs use `tests` unless given a path,
every run carries a message naming the file, and `verify` reports a
`pytest config` error. A `pyproject.toml` with both `[tool.pytest]` and
`[tool.pytest.ini_options]` non-empty, which pytest rejects, is treated the
same way.

These cases still need `--test-folder` or a path in `extra_args`:

- No `testpaths`, with the tests outside `tests/`.
- The pytest config in an INI file (see above): move it into `pyproject.toml`
  or `pytest.toml`.

Known limit: pytest locates its config from the test-path arguments upward,
so a config file in `tests/` or a parent folder can win without mcp-tools-py
noticing.

---

## Pylint reference

Full list of pylint message codes and categories:
[pylint messages overview](https://pylint.readthedocs.io/en/stable/messages/messages_overview.html)
