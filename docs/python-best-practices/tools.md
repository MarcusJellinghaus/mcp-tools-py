# Tools

What each tool does, when to run it, how to set it up, and why.

There are two kinds: **check tools** find problems in the code, and [**development tools**](#development-tools) help the LLM to read and change it.

## Overview of the check tools

| Tool | What it does | Level | MCP tool |
|---|---|---|---|
| [pytest](#pytest) | Runs the tests | 1 | `run_pytest_check` |
| [ruff format](#ruff) | Formats code, sorts imports | 1 | `run_format_code` |
| [ruff](#ruff) | Fast linter | 1, more rules at 3 | `run_ruff_check`, `run_ruff_fix` |
| [mypy](#mypy) | Checks types | 2, strict at 3 | `run_mypy_check` |
| [Coverage](#coverage) | Shows code that no test reaches | 2 | `run_pytest_check` with `coverage=True` |
| [pylint](#pylint) | Slower, deeper linter | 3 | `run_pylint_check` |
| [import-linter](#import-linter) | Checks import rules | 3 | `run_lint_imports_check` |
| [tach](#tach) | Checks module boundaries | 3 | `run_tach_check` |
| [vulture](#vulture) | Finds unused code | 3 | `run_vulture_check` |
| [deptry](#deptry) | Compares imports with declared dependencies | 3 | `run_deptry_check` |
| [File size check](ci-and-repo.md#file-size-limit) | Limits the lines per file | 3 | `check_file_size` (mcp-workspace) |

The MCP tools come from [mcp-tools-py](#mcp-tools-py), except for the file size check.

## When to run what

Fast checks run often, slow ones run late. Every check runs at least once before a merge.

| Check | While coding | After each task | At the end | CI |
|---|---|---|---|---|
| ruff | ✓ | ✓ | ✓ | ✓ |
| mypy | ✓ | ✓ | ✓ | ✓ |
| pytest | changed modules | – | all unit tests | all tests |
| ruff format | before each commit | before each commit | before each commit | check only |
| pylint, import-linter, tach, vulture, deptry, file size | when needed | – | – | ✓ |
| Coverage | when needed | – | – | report only |

- **While coding:** you work with the LLM in a session.
- **After each task, at the end:** the LLM works alone through a plan. These columns show the defaults of [mcp-coder](mcp-coder-process.md#how-the-checks-drive-the-implementation).
- **When needed:** for example, run import-linter after moving code to another module.

## About the settings

The snippets are a start, not a complete setup. Replace `my_package` with the name of your package. For complete files, see this repository ([`pyproject.toml`](../../pyproject.toml), [`.importlinter`](../../.importlinter), [`tach.toml`](../../tach.toml)) or [mcp-coder](https://github.com/MarcusJellinghaus/mcp_coder), which is larger and has more rules.

They show what works for us. Your project may need something else.

**One habit helped us most:** when you ignore a rule or a finding, write the reason next to it. Later, you and the LLM can see whether it is still needed.

## Packages your project needs

`mcp-tools-py` installs pytest, ruff, mypy, pylint, import-linter, tach, vulture and deptry. Your `dev` list stays short:

```toml
[project.optional-dependencies]
dev = [
    "mcp-tools-py",
    "pytest-cov",    # coverage
    "ruff~=0.17.2",  # a new version can change rules and formatting
]
```

Install it in your project's environment. Then your session and CI can use the same tools.

**mcp-tools-py in its own environment?** Then your project also needs pytest, pytest-json-report, pytest-xdist, mypy, pylint and deptry, because these run in your project's environment. See [Environment Configuration](../../README.md#environment-configuration).

## pytest

Runs the tests. It is the only check that shows whether the code does the right thing.

**With mcp-tools-py:**

- **Dynamic number of workers:** on Windows and Linux, `-n auto` uses about half of the CPU cores that are free at that moment. This helps when several LLM sessions run tests on the same computer. You can also set a fixed number: see [User Configuration](../user-config.md#pytest_workers).
- **Short results:** if all tests pass, the LLM gets a few lines with the numbers. If tests fail, it gets the error messages and shortened details, not the whole output.
- **No false success:** if your filter selects no test at all, the reply doesn't say "passed".

```toml
[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = "-n auto --strict-markers"
markers = [
    "integration: tests that need external resources",
]
```

| Setting | Why |
|---|---|
| `-n auto` | Runs tests in parallel. Fast tests get run more often |
| `--strict-markers` | A misspelt marker is an error. Otherwise the test silently ends up in the wrong group |
| `markers` | Separates fast unit tests from slow integration tests that run later |

mcp-coder also sets `--tb=short`: shorter error messages save context.

**Markers are easy to get wrong:** tests can stop running without anybody noticing. See [Test markers](test-markers.md) for how to use them, when each group runs, and the mistakes we made.

## ruff

Two tools in one. The linter finds bugs, insecure code, outdated syntax and missing docstrings. The formatter gives all code one layout, which keeps diffs small.

**With mcp-tools-py:** `run_ruff_check` never changes a file; only `run_ruff_fix` does. `run_format_code` sorts the imports and formats in one call.

```toml
[tool.ruff]
target-version = "py311"
line-length = 88

[tool.ruff.format]

[tool.ruff.lint]
select = [
    "E",   # style errors (pycodestyle)
    "F",   # real mistakes: undefined names, unused imports (Pyflakes)
    "I",   # import order (isort)
    "B",   # likely bugs (flake8-bugbear)
    "UP",  # outdated syntax (pyupgrade)
]
ignore = ["E501"]  # line length is the formatter's job
```

An empty `[tool.ruff.format]` table is enough to tell `run_format_code` to use ruff. See [formatter selection](../pyproject-configuration.md#toolmcp-tools-py-formatter--formatter-selection).

**These groups helped us at level 3.** Add them one by one, and keep what is useful for you:

| Group | Finds |
|---|---|
| `C4`, `SIM` | Code that can be simpler |
| `S` | Insecure code |
| `ANN` | Missing type hints. We ignore `ANN401`, because `Any` is sometimes correct |
| `D`, `DOC` | Missing or incomplete docstrings. We leave them out for tests |
| `PLE`, `PLW` | Errors and warnings known from pylint |
| `PLC0415` | Imports inside functions, which often hide an import cycle |

**What cost us time:**

- **`DOC` can silently check nothing.** These are preview rules. We set `preview = true` and `explicit-preview-rules = true`, and then name each rule: `"DOC201", "DOC501", …`
- **Some `D` rules contradict each other.** Choosing one style solves it: `[tool.ruff.lint.pydocstyle] convention = "google"`
- **`S101` forbids `assert`**, which tests need. We ignore it for `tests/`.
- **`TRY400` and `PLR` didn't work for us:** the first printed the same stack trace several times, the second gave too much advice.

### Complexity

Rule `C901` finds functions with many `if`s and loops. In our experience it works well as a hint: a high number often means that the design needs a second look. So you can leave it out of `select` and ask for it now and then:

> Run `run_ruff_check(select=["C901"])`. For each function it finds: does the design need a change, or is the function fine as it is?

The limit is 10 by default. With `max-complexity = 15` under `[tool.ruff.lint.mccabe]` you see only the bigger cases. mcp-coder uses 15 as a strict limit, which works too. More: [Signals, not gates](maturity-levels.md#signals-not-gates).

## mypy

Checks types. It finds wrong calls and missing `None` checks without running the code.

**With mcp-tools-py:** your settings decide how strict it is; nothing is added. If mypy stops early, the reply says that there may be more errors.

```toml
[tool.mypy]
python_version = "3.11"
strict = true
warn_unreachable = true
mypy_path = "src"
namespace_packages = true
explicit_package_bases = true
```

| Setting | Why |
|---|---|
| `strict` | Without it, mypy doesn't look inside functions that have no type hints. It reports "passed" but has checked very little |
| `warn_unreachable` | Not part of `strict`. Finds code that can never run, often a wrong condition |
| `mypy_path`, `namespace_packages`, `explicit_package_bases` | Let mypy find your modules in a `src/` layout |

**Library without type information?** First look for a stub package, such as `types-requests`, and add it to your `dev` packages. Only if there is none, ignore that one library:

```toml
[[tool.mypy.overrides]]
module = ["some_library.*"]
ignore_missing_imports = true
```

mcp-coder turns off `union-attr` and `unreachable` for its tests, because mocks and assertions cause false findings there.

More: [How mypy reads `pyproject.toml`](../pyproject-configuration.md#how-mypy-reads-pyprojecttoml).

## pylint

Finds some errors that ruff doesn't, and import cycles. ruff is fast and does most of the work. pylint needs more time but looks deeper, so it runs only in CI.

**With mcp-tools-py:** it runs in parallel automatically, on Windows and Linux also with a [dynamic number of workers](../user-config.md). The most severe findings come first, and common ones include a hint how to fix them.

```toml
[tool.pylint.messages_control]
disable = [
    "C",      # conventions: ruff's job
    "R",      # refactoring advice: too many opinions
    "W0611",  # unused import: ruff F401
    "W0621",  # redefined name: normal for pytest fixtures
    "W0613",  # unused argument: normal for pytest fixtures
    "W0212",  # access to private members: needed in some tests
]
enable = ["R0401"]  # import cycles
```

| Setting | Why |
|---|---|
| Disable `C` and `R` | Keeps the real errors and warnings, removes the noise |
| Enable `R0401` | Finds import cycles between any two modules. Cycles make the import order fragile, and layers lose their meaning |
| Disable what ruff already checks | One finding should appear once, not twice |
| Disable the three pytest cases | Otherwise normal test code is full of findings |

## import-linter

Checks import rules. It protects your layers and keeps each external library in one place.

**With mcp-tools-py:** the result and the broken rules come first, so the LLM can't miss them in a long report.

The rules are in their own file `.importlinter`, not in `pyproject.toml`: the LLM reads `pyproject.toml` often, and long rules would fill its context each time.

```ini
[importlinter]
root_package = my_package
include_external_packages = True

[importlinter:contract:layers]
name = Layers
type = layers
layers =
    my_package.cli
    my_package.services | my_package.reports
    my_package.utils

[importlinter:contract:requests_isolation]
name = Only the client uses requests
type = forbidden
source_modules =
    my_package
forbidden_modules =
    requests
ignored_imports =
    my_package.client -> requests
broken_contract_guidance = Call the functions in my_package.client instead of importing requests.
```

| Setting | Why |
|---|---|
| `layers` | Imports go down only. A change in the CLI can't break the utilities |
| `a \| b` on one line | Modules on the same level stay independent of each other |
| `forbidden` with one exception | One module owns an external library. You can replace or mock the library in one place |
| `include_external_packages` | Needed for rules about external libraries |
| `broken_contract_guidance` | Shown when the rule is broken. It tells the LLM what to do instead, not only what is wrong |

**Good to know:**

- Every module you name must exist, and every exception must match a real import. Otherwise the check stops with an error. This keeps the rules up to date.
- If `client` is a package with several files, write `my_package.client.** -> requests`.
- Older versions call the setting `ignore_imports`. The old name still works, with a warning.
- import-linter sees imports only. It can't see a program started with `subprocess`.

**Inside a package**, import the module you need directly, not through the package's `__init__.py`. An `__init__.py` that imports everything creates dependencies that nobody wanted.

## tach

Checks module boundaries: each module declares which other modules it may use.

**With mcp-tools-py:** violations are grouped by module pair, for example all imports from `cli` to `utils`.

**Why also import-linter?** tach is good at this overview of modules. import-linter is good at detailed rules, such as "only this module may import `requests`". See [Dependency Management](../architecture/dependencies/readme.md).

The rules are in `tach.toml`:

```toml
source_roots = ["src"]
exact = false
forbid_circular_dependencies = true

[[modules]]
path = "my_package.cli"
depends_on = [{ path = "my_package.services" }]

[[modules]]
path = "my_package.services"
depends_on = [{ path = "my_package.utils" }]

[[modules]]
path = "my_package.utils"
depends_on = []
```

| Setting | Why |
|---|---|
| **Every module has an entry** | tach ignores imports of modules it doesn't know. A missing entry means a missing check |
| `forbid_circular_dependencies` | Finds cycles between the declared modules |
| `exact = false` | `depends_on` lists what is allowed, not what must be used |

## vulture

Finds unused code. Less code means less to read and less to misunderstand.

**With mcp-tools-py:** it uses `vulture_whitelist.py` automatically if the file exists. The confidence is always 60 unless the call sets another value; `min_confidence` in `pyproject.toml` has no effect.

```bash
vulture src tests vulture_whitelist.py --min-confidence 60
```

| Setting | Why |
|---|---|
| Whitelist file | Some code is only called by a framework. List it with a comment: `_.run_check  # called by FastMCP`. Create the file first, even if it is empty |
| Check `src` **and** `tests` | Finds unused test helpers too. The downside: code that only a test uses is not reported |

Review the whitelist now and then: it can hide code that is really unused today.

## deptry

Compares the imports with the declared dependencies, and finds missing and unused packages.

Your code can import a package that is only installed because another package needs it. It works until that other package changes.

**With mcp-tools-py:** it checks only your source folders, not the tests.

```toml
[tool.deptry]
known_first_party = ["my_package"]
optional_dependencies_dev_groups = ["dev"]

[tool.deptry.per_rule_ignores]
DEP002 = ["uvicorn"]  # started as a command, never imported
```

| Setting | Why |
|---|---|
| Run on `src` only | In tests it reports many findings that don't matter |
| `optional_dependencies_dev_groups` | Tells deptry which packages are only for development. It reports them if `src` imports one |
| `per_rule_ignores` | `DEP002` reports packages that are never imported. Some are needed anyway, because your project runs them as a program |

## Coverage

Shows code that no test reaches. pytest measures it with `pytest-cov`.

**With mcp-tools-py:** instead of a long table, the LLM gets the biggest gaps with function names and line numbers. It can also look at the last result again without running the tests.

It needs no settings to start. We don't set a minimum (`fail_under`), because we use coverage as a [signal, not a gate](maturity-levels.md#signals-not-gates).

**Do your tests start other Python programs?** Code that runs there counts as "not covered" by default. `patch = ["subprocess"]` under `[tool.coverage.run]` includes it.

## mcp-tools-py

Gives the LLM all these checks as [MCP tools](../../README.md#available-tools). Why not the command line?

- **Results made for an LLM:** the output of the tools is shortened and sorted, so it doesn't fill the context window. Findings are grouped by rule, with details for the first rules only. `max_issues` shows more; `max_issues=0` shows only the numbers.
- **Safer:** the LLM can run these tools without getting access to a shell.
- **Less to configure:** the tools find your source and test folders and read your project's configuration.
- **Clear problems:** a timeout is reported as a timeout, not as a finding.

```toml
[tool.mcp-tools-py]
formatter = "ruff"
```

| Setting | Why |
|---|---|
| `formatter` | States the formatter clearly instead of detecting it |
| `script-directories = ["tools"]` | Optional. The formatter, ruff, mypy and pylint then also check scripts outside `src` and `tests`. The folder must exist, otherwise the checks stop with an error |
| `pytest-timeout = 900` | Optional. For test suites that run longer than the default of 5 minutes |

All settings: [Project Configuration](../pyproject-configuration.md).

## Development tools

The tools above check code. These MCP tools help the LLM to read and change it:

| Task | MCP tools | Why not just edit or search? |
|---|---|---|
| Move or rename code | `move_symbol`, `move_module`, `rename_symbol` | They update all imports in one step. `dry_run=True` shows the plan first |
| Find out where code is used | `find_references`, `list_symbols` | They understand the code. A text search also finds comments and other things with the same name |
| Look into a library | `get_library_source`, `search_library_files` | The LLM reads the version you have installed, instead of relying on its memory |

After a move, look at the strings in `@patch("...")`: `move_symbol` lists them, but doesn't change them.

They help most when you [split a large file](ci-and-repo.md#file-size-limit) or clean up the architecture.

## Introduce a tool with your LLM

This used to be days of boring work. An LLM does most of it, and you review the result. One tool or rule group at a time:

> Add mypy to this project, with the settings from this page: <link>. Show me how many findings there are, grouped by type, before you change anything. Then fix one group per commit. Don't change any behaviour, and don't silence a finding without a reason.

Too many findings? [Freeze the old ones first](maturity-levels.md#climb-in-small-steps).

**Tests need more care:** an LLM easily writes tests that only confirm what the code does today, including its bugs. Tell it what to look for:

> Run the tests with coverage and show me the most important code without tests. For each function, list the cases that matter: normal, edge and error cases. Wait for my OK, then write the tests. If a test shows a bug, tell me. Don't adapt the test to the bug.

## Also supported

mcp-tools-py also runs black, isort and bandit. They are good tools. For our own code we found no relevant advantage over ruff, so we use ruff for all three and have fewer tools to configure. If your project already uses them, there is no need to change.

| Tool | What we use in ruff |
|---|---|
| black | `ruff format` |
| isort | ruff rule group `I` |
| bandit | ruff rule group `S` |
