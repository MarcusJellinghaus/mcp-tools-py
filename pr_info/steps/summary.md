# Summary — #362 refactor(rope_tools): run git checks through execute_command, not subprocess

## Goal

Every program that `src` starts goes through `mcp_tools_py.utils.subprocess_runner`
(the shim over mcp-coder-utils). `rope_tools.py` is the last exception: its two git
helpers call `subprocess.run` directly. This change removes that exception and adds
a contract so a new direct `subprocess` import breaks the import-linter check.

## Architectural / design changes

- **Single route for starting programs.** `_is_git_repo` and `_is_git_tracked` call
  `execute_command`, like the rope subprocess in the same file does already.
  `rope_tools.py` stops importing `subprocess`.
- **New import-linter contract `subprocess_isolation`** (`forbidden`):
  `mcp_tools_py` must not import `subprocess`. No `ignore_imports`. Its
  `broken_contract_guidance` points to `mcp_tools_py.utils.subprocess_runner`.
  The contract ID matches mcp_coder's. Unlike mcp_coder's, it covers only
  `mcp_tools_py`: `tests/` and `tools/` are out of scope.
- **Error handling moves from exceptions to result fields.** `execute_command` does
  not raise on a timeout or a missing `git`. It sets `timed_out` / `execution_error`
  and a non-zero `return_code`. The helpers keep their return values:

  | Case | `_is_git_repo` | `_is_git_tracked` |
  |---|---|---|
  | exit code 0 | `True` | `True` |
  | other exit code | `False` | `False` |
  | git missing or timeout (5 s) | `False` | `True` (assume tracked) |

  `_is_git_tracked` must look at `timed_out` and `execution_error` as well as the
  return code. Otherwise a failed check looks like "not tracked", and
  `move_module` refuses by mistake. A missing git or a timeout is now logged by
  `execute_command`. Before this change it was silent, which is acceptable.
- **Ruff ignores tightened.**
  - `S404` is removed: it is a preview rule that this repo doesn't select.
  - The `S607` per-file entry for `rope_tools.py` is removed.
  - `S603` moves from the global `ignore` to the per-file ignores of
    `tests/**/*.py` and `tools/**`, so `src` is checked for it again.
- **Known gap** of the contract: it doesn't see `asyncio.subprocess` or `os.system`.
  Neither is used in `src`.

## Files modified

| File | Change |
|---|---|
| `src/mcp_tools_py/refactoring/rope_tools.py` | Both git helpers use `execute_command`; the `subprocess` import is removed |
| `tests/test_refactoring/test_rope_tools.py` | One short parametrized test for the git-missing / timeout case |
| `.importlinter` | New `subprocess_isolation` contract |
| `docs/architecture/architecture.md` | The contract count and list, and one line in "Dependency Rules" |
| `pyproject.toml` | Ruff `ignore` / `per-file-ignores` clean-up |

No files or folders are created, apart from these planning files.

## Steps

1. `step_1.md`: git helpers through `execute_command`, with a test.
2. `step_2.md`: the `subprocess_isolation` contract and the architecture docs.
3. `step_3.md`: the ruff ignore clean-up.

## Out of scope

- The direct `subprocess` use in `tests/`.
- `tools/tach_docs.py`.
- A separate test for the contract.
