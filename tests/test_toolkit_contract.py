"""PythonToolkit conforms to the shared toolkit contract."""

from pathlib import Path

from mcp_coder_utils.toolkit_contract import check_toolkit

from mcp_tools_py.toolkit import PythonToolkit


def _write_sample_project(project_dir: Path) -> None:
    (project_dir / "tests").mkdir(parents=True)
    (project_dir / "tests" / "test_sample.py").write_text(
        "def test_passes():\n    assert 1 + 1 == 2\n\n\n"
        "def test_fails():\n    assert 1 == 2\n"
    )


def test_python_toolkit_conforms_to_contract(tmp_path: Path) -> None:
    _write_sample_project(tmp_path)
    assert check_toolkit(PythonToolkit(), tmp_path) == []
