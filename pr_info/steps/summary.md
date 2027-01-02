# Summary: split `rope_tools.py` by operation (#375)

Pure refactoring, no change of behaviour. One pull request, five steps, one commit each.

## Design changes

| Module in `src/mcp_tools_py/refactoring/` | Content |
|---|---|
| `rope_tools.py` | shared helpers only: `RopeOutcome`, `RopeStatus`, gitignore and rope project setup, symbol lookup, change formatting, `_run_rope_subprocess`, `_raise_unless_done` |
| `move_symbol.py` | move symbol and the helpers only it uses |
| `move_module.py` | move module and the helpers only it uses (including the git check) |
| `rename_symbol.py` | rename symbol |

- Dependencies point one way: the three operation modules import from `rope_tools.py`, never the reverse.
- `__init__.py` and `rope_cli.py` import each operation from its own module. No re-exports in `rope_tools.py`.
- The parent/child process design, `RopeOutcome` statuses and all user-facing texts stay as they are.
- `_move_symbol_impl` is split into one check function and two text builders (step 5).
- Log records of moved code come from the new modules' loggers.
- Tests mirror the modules.

## Steps

1. [Shared test setup and tests that belong to no operation](step_1.md)
2. [Rename symbol](step_2.md)
3. [Move module](step_3.md)
4. [Move symbol, finish the split](step_4.md)
5. [Split `_move_symbol_impl`](step_5.md)

## Files

**Created**
- `src/mcp_tools_py/refactoring/{rename_symbol,move_module,move_symbol}.py`
- `tests/test_refactoring/{test_rename_symbol,test_move_module,test_move_symbol,test_rope_cli}.py`
- `tests/test_refactoring/_rope_helpers.py`

**Modified**
- `src/mcp_tools_py/refactoring/{rope_tools,__init__,rope_cli}.py`
- `tests/test_refactoring/{test_rope_tools,test_integration,test_refactoring_tools,conftest}.py`
- `tests/test_main_args.py`
- `docs/architecture/architecture.md`
- `.large-files-allowlist`

**Deleted**
- `tests/test_refactoring/test_rope_outcome.py`

**Not touched:** `pydeps_graph.dot` / `.svg`, `.importlinter`, `tach.toml`.

## Rules for every step

- Follow `.claude/knowledge_base/refactoring_principles.md`. The only extra edit allowed is the split in step 5.
- **No new tests.** The existing tests are the safety net; they move unchanged apart from imports and patch targets.
- **Move code with `move_symbol`** (`mcp__mcp-tools-py__move_symbol`, `timeout_seconds=300`). Don't retype functions. The shared helpers keep their underscore names.
- **Test count:** before changing anything, run `tests/test_refactoring` and `tests/test_main_args.py` (`markers=["not integration"]`) and note the number of tests. It must be the same at the end of the step.
- If the tool changes a function or test body in a way that fixing imports and qualified names (`some_module._x` → `_x`) cannot repair, write one line to `pr_info/.blocked.txt` and stop.

## After each move

Do all of this before the next tool move. The tool runs from this repo's `src`, and `rope_cli.py` still imports from the old place until fixed.

1. `replace_in_files`: `src.mcp_tools_py` → `mcp_tools_py` in `src/mcp_tools_py/refactoring/` and `tests/` (only the files the move wrote).
2. Fix imports and patch targets by hand (`edit_file`). The tool gets imports wrong and does not report the files that import moved functions. This includes imports inside test bodies.
3. Check that no qualified rewrite such as `move_symbol._missing_paths(` appeared.
4. Imports of `rope` and `igittigitt` stay inside functions.
5. New source files: add a module docstring; add `logger = logging.getLogger(__name__)` where the code logs, instead of importing `logger` from `rope_tools`. New test files: add a module docstring.
6. Remove section headings in the source test file that have nothing left under them.
7. After a source move, run `tests/test_refactoring/test_lazy_imports.py` to confirm the package still imports.

Patches of `execute_command` stay on `mcp_tools_py.refactoring.rope_tools.execute_command`, because `_run_rope_subprocess` stays there. The one exception is named in step 3.
