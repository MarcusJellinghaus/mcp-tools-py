# Test Markers

A marker is a label on a test. It lets you run some tests now and others later.

It looks simple, but it is easy to get wrong, and you don't notice: the tests are green, although some never ran. The [mistakes below](#mistakes-we-made) all happened in our projects.

## The idea

| | Unit test | Integration test |
|---|---|---|
| **What it does** | Tests your code alone; everything else is replaced by a fake | Uses something real: Git, a server, another program |
| **Speed** | Milliseconds | Seconds or minutes |
| **Marker** | None | `integration`, or a more precise name |
| **When it runs** | All the time | Later |

The LLM runs the unit tests again and again while it works. If slow tests are mixed in, every round takes minutes, and a missing login looks like a bug in the code.

## Start with one marker

```toml
[tool.pytest.ini_options]
addopts = "-n auto --strict-markers"
markers = [
    "integration: starts real programs or needs external resources",
]
```

```python
@pytest.mark.integration
def test_clone_repository() -> None: ...
```

For a whole file, write `pytestmark = pytest.mark.integration` at the top.

| When | Which tests | Call |
|---|---|---|
| While coding | Unit tests of the changed modules | `run_pytest_check(markers=["not integration"], extra_args=["tests/test_x.py"])` |
| Before you finish | All unit tests | `run_pytest_check(markers=["not integration"])` |
| When you change the code behind them | The integration tests for it | `run_pytest_check(markers=["integration"], extra_args=["tests/test_git.py"])` |
| CI, on every push | Everything, in two jobs | `pytest -m "not integration"` and `pytest -m "integration"` |

Write the first three lines into your `CLAUDE.md`. Otherwise the LLM runs either everything or too little.

## When one marker is not enough

Split the marker when some tests must run **at a different time**. Ask what a test needs, not how slow it is:

| The test needs | Example from mcp-coder | When it runs |
|---|---|---|
| Nothing real | no marker | All the time |
| A program on the same machine | `git_integration`, `textual_integration` | CI, on every push |
| A login, a network service, or money | `llm_integration`, `jenkins_integration` | Not on every push: on a schedule, or when you ask for it |

Two things that helped us:

- **Replace** the general `integration` marker instead of keeping it next to the new ones. One marker per test is easiest to follow.
- **Let every name end in `integration`.** mcp-coder uses this ending to find the unit tests: see [below](#with-mcp-tools-py-and-mcp-coder).

The unit tests are now everything without one of these markers:

```bash
pytest -m "not git_integration and not llm_integration"
```

## Mistakes we made

| Mistake | What happened | What we do now |
|---|---|---|
| **A new marker, but no CI job for it** | The unit test job excluded `textual_integration`, and no other job ran it. 284 tests never ran in CI | Add the marker and its CI job in the same commit |
| **`not integration` with several markers** | It excludes only the marker with exactly this name. Tests with `git_integration` and `llm_integration` still ran, including real LLM calls | Exclude every marker by its full name |
| **Green, but skipped** | 7 of 9 LangChain tests were skipped on every run, because the login was missing. The job stayed green | Show skipped tests with `-rfEs`. Let one test per external group fail if the login is missing |
| **Two markers on one test** | The only tests with `integration` also had an excluded marker. The group was always empty | One marker per test |
| **A unit test without a fake** | Some unit tests called the real Claude CLI. They passed, so nobody noticed | Tests without a marker use fakes for everything real |
| **The same filter in many places** | CI, `CLAUDE.md` and scripts had different lists of markers | Keep few copies, and update all of them together |

**And one trap we could avoid:** a spelling mistake. Without `--strict-markers`, `-m "not integratoin"` excludes nothing: all tests run, and the result is green. With it, pytest stops with an error. For names after `-m`, this needs pytest 9.2 or later.

**Better not in `addopts`: the `-m` filter.** A second `-m` in the call replaces it completely, and the excluded tests run after all.

## Let a test watch the markers

With more than about three markers, it is easy to forget one. mcp-coder has a test that reads `pyproject.toml` and `ci.yml`. It fails if a marker is in no CI job and not on a list of exceptions with a reason: [`test_ci_markers.py`](https://github.com/MarcusJellinghaus/mcp_coder/blob/main/tests/test_ci_markers.py).

> Read this test: <link>. Write the same check for my project. Then show me which of my markers never run in CI, and which tests use something real but have no marker.

## With mcp-tools-py and mcp-coder

**`run_pytest_check`:**

- Several entries in `markers` are combined with "and": `markers=["not git_integration", "not llm_integration"]`.
- If a run fails because of an unknown marker, the reply lists the markers that exist.
- If no test was selected, it doesn't report success. But if all selected tests were skipped, it does: look at the number of skipped tests.

**mcp-coder** finds the groups by the ending of their names:

| When | Which tests |
|---|---|
| After the last task | All tests except those with a marker that ends in `integration` |
| After a rebase | Unit tests and local integration tests, without the external ones |

A marker with another name, such as `slow`, counts as a unit test here. Tell mcp-coder which markers are external with [`external-markers`](../pyproject-configuration.md#toolmcp-codertoolkitmcp-tools-py-external-markers--testunattended-exclusions).
