# Step 1 — Contract test for PythonToolkit

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_1.md`).
> Implement exactly this step: create `tests/test_toolkit_contract.py` as
> specified below. Do not modify anything under `src/`. Run the project's
> checks, then make one commit containing only this file.

## WHERE

- Create `tests/test_toolkit_contract.py`.
- It must stay under `tests/`, so the autouse fixtures in `tests/conftest.py`
  (`_clear_virtual_env`, `_clear_pytest_env`, `_clear_environment_info_cache`,
  `_isolate_cpu_workers`) apply. They keep `VIRTUAL_ENV` and `PYTEST*`
  variables out of the inner pytest run.

## WHAT

```python
def _write_sample_project(project_dir: Path) -> None: ...

def test_python_toolkit_conforms_to_contract(tmp_path: Path) -> None: ...
```

## HOW

Imports:

```python
from pathlib import Path

from mcp_coder_utils.toolkit_contract import check_toolkit

from mcp_tools_py.toolkit import PythonToolkit
```

- Import `check_toolkit` directly from `mcp_coder_utils`. Do not use a shim or
  `pytest.importorskip`, because a skip would hide a missing module in CI.
- Add no marker; this is the unit tier.
- Follow the style of `_write_failing_project` in `tests/test_toolkit_test.py`.

## ALGORITHM

```
_write_sample_project(project_dir):
    mkdir project_dir / "tests" (parents=True)
    write tests/test_sample.py:
        def test_passes(): assert 1 + 1 == 2
        def test_fails():  assert 1 == 2
    (no pyproject.toml)

test_python_toolkit_conforms_to_contract(tmp_path):
    _write_sample_project(tmp_path)
    assert check_toolkit(PythonToolkit(), tmp_path) == []
```

## DATA

- `check_toolkit` returns `list[str]`, with one entry per broken contract rule.
  `[]` means `PythonToolkit` conforms.
- Comparing with `== []` makes pytest print every problem when the test fails.

## Preconditions

- If `from mcp_coder_utils.toolkit_contract import check_toolkit` fails with
  `ImportError` (the venv was built before mcp-coder-utils#102), write one line
  to `pr_info/.blocked.txt` and stop.
- If the test fails because `check_toolkit` returns a non-empty list, write one
  line to `pr_info/.blocked.txt` quoting the returned problems and stop. Do not
  change `src/` to make it pass.

## Commit

One commit containing only `tests/test_toolkit_contract.py`, e.g.
`test(toolkit): run the toolkit contract test against PythonToolkit`.
