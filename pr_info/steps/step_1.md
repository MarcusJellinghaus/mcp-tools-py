# Step 1: shared test setup and tests that belong to no operation

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_1.md`. Implement step 1 only, following the rules and the "After each move" list in the summary. This step changes test files only.

## WHERE / WHAT

All in `tests/test_refactoring/` unless stated. Move with `move_symbol`, in this order.

| Symbols | From | To |
|---|---|---|
| `sample_project` | `test_rope_tools.py` | `conftest.py` |
| `project` | `test_rope_outcome.py` | `conftest.py` |
| `_fake_execute`, `_child` | `test_rope_outcome.py` | `_rope_helpers.py` (new) |
| `test_rope_cli_returns_json_error_on_exception`, `test_rope_cli_unknown_operation` | `test_rope_tools.py` | `test_rope_cli.py` (new) |
| `test_rope_cli_prints_status` | `test_rope_outcome.py` | `test_rope_cli.py` |
| `test_cli_parse_args_default_timeout`, `test_cli_parse_args_custom_timeout` | `test_rope_tools.py` | `tests/test_main_args.py` |
| `test_refactoring_tools_init_stores_timeout` | `test_rope_tools.py` | `test_refactoring_tools.py` |

## HOW

- Helpers are imported as `from tests.test_refactoring._rope_helpers import _child, _fake_execute` (pattern of `tests/_pytest_results.py`). `_child` is used in a `parametrize` list, so it is not a fixture.
- Fixtures are found through `conftest.py`: remove any import of `sample_project` or `project` the tool added.
- The function-local imports inside moved tests stay as they are.
- `test_rope_tools.py`: remove the `# --- Shared fixture ---` heading.

## ALGORITHM / DATA

None: moves only.

## TESTS

- `tests/test_refactoring/` and `tests/test_main_args.py`.
- Slow/integration: none.
