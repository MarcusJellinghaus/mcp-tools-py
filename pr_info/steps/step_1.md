# Step 1: `PythonEnvironment.source` and `via_path`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`.
> Follow TDD: write the tests first, then the implementation.  Run pylint,
> mypy and pytest (`markers=["not integration"]`) until all pass, format the
> code, and make exactly one commit.

## WHERE

- `src/mcp_tools_py/utils/python_environment.py`
- `tests/test_python_environment.py`
- `docs/architecture/architecture.md` (the `utils/python_environment.py` entry)

## WHAT

```python
from dataclasses import dataclass, field

@dataclass(frozen=True)
class PythonEnvironment:
    interpreter: Path
    source: str | None = field(default=None, compare=False)
    via_path: bool = field(default=False, compare=False)
```

`resolve(cls, python_executable=None, venv_path=None) -> "PythonEnvironment"`:
the signature and return type are unchanged.

## HOW

- `resolve` already computes `source` (`"--venv-path"`,
  `"--python-executable"`, `"sys.executable"`).  Pass it to the constructor.
- On the `shutil.which` branch, construct with `via_path=True`.
- Document both fields in the class docstring's `Attributes:` section.
- Add the two fields to the `PythonEnvironment` entry in
  `docs/architecture/architecture.md`.  Keep "Pure path work, no subprocess".

## ALGORITHM (`resolve`)

```
if venv_path:            python, source = <venv layout>, "--venv-path"
elif python_executable:  python, source = Path(python_executable), "--python-executable"
else:                    python, source = Path(sys.executable), "sys.executable"
if not os.path.exists(python):
    on_path = shutil.which(str(python)) or raise FileNotFoundError(...)   # unchanged
    return cls(Path(on_path), source=source, via_path=True)
return cls(python, source=source)
```

## DATA

Each `PythonEnvironment` now carries `source` (one of the three strings above,
or `None` when constructed directly) and `via_path` (`bool`).  Equality and
hashing still use only `interpreter`.

## Tests (write first) in `tests/test_python_environment.py`

Add to `TestResolve`, or to a new `TestSource` class:
- `--venv-path` → `source == "--venv-path"`, `via_path is False`
- existing `--python-executable` path → `source == "--python-executable"`, `via_path is False`
- bare name found by the patched `shutil.which` → `source == "--python-executable"`, `via_path is True`
- no arguments → `source == "sys.executable"`, `via_path is False`
- `PythonEnvironment(p) == PythonEnvironment(p, source="x", via_path=True)`
- `PythonEnvironment(p)` (positional) has `source is None` and `via_path is False`
