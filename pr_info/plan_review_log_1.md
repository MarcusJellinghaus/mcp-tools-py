# review-plan review log 1

## Round 1 — 2026-12-24

**Findings**:

`pr_info/steps/step_2.md:101` — medium — The test called `test_no_git_shows_only_folders` only covers "not a repo" (`GIT_CEILING_DIRECTORIES`). The issue's "no git" case, where git is missing and `execute_command` returns `execution_error` (it catches `FileNotFoundError`), has no test. Add one that makes `execute_command` return a `CommandResult` with `execution_error` set, or empties `PATH`, and expect `("ok", "src", None)`.
`pr_info/steps/step_2.md:82` — medium — `_is_inside` goes into `utils/project_config.py`, and #353 will reuse it, but the TESTS list has no direct test for it in `tests/test_project_config.py`. Add a short parametrized test: equal keys, nested key, a sibling with the same prefix (`src` vs `srcx`), `()` containing every key, and the reverse direction returning False.
`pr_info/steps/step_1.md:62` — low — The tests in `tests/test_python_layout.py` (steps 1 and 2) need a real `git` binary but don't say how to behave without one. `.claude/knowledge_base/python.md` asks for a skip in that case, so add `pytest.mark.skipif(shutil.which("git") is None, ...)`.

**Decisions**:

tasks

- In pr_info/steps/step_2.md (around line 101), add a test to the TESTS list for the 'git not installed' case: make `execute_command` return a `CommandResult` with `execution_error` set (or run with an empty `PATH`), and expect `("ok", "src", None)`. Keep the existing `test_no_git_shows_only_folders` test for the 'not a repo' case (`GIT_CEILING_DIRECTORIES`), and rename it or add a docstring so the two cases are clearly different.
- In pr_info/steps/step_2.md (around line 82), add a short parametrized test of `_is_inside` in `tests/test_project_config.py` to the TESTS list. Cases: equal keys -> True, nested key -> True, a sibling with the same prefix (`src` vs `srcx`) -> False, `()` contains every key -> True, and the reverse direction (parent inside child) -> False.
- In pr_info/steps/step_1.md (around line 62) and the matching part of step_2.md, say that the tests in `tests/test_python_layout.py` that need a real `git` binary use `pytest.mark.skipif(shutil.which("git") is None, reason=...)`, as `.claude/knowledge_base/python.md` asks.

**Changes**:

applied
applied
applied
applied

## Round 2 — 2026-12-24

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
