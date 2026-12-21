"""Tests for locate_pytest_config in mcp_tools_py.utils.pytest_config_file."""

import itertools
from pathlib import Path

import pytest

from mcp_tools_py.utils.project_config import read_pyproject_tool_tables
from mcp_tools_py.utils.pytest_config_file import (
    PytestConfigFile,
    locate_pytest_config,
)

# Each file with content that makes it a pytest config, in pytest's order.
_ORDERED = (
    ("pytest.toml", ""),
    (".pytest.toml", ""),
    ("pytest.ini", "[pytest]\n"),
    (".pytest.ini", "[pytest]\n"),
    ("pyproject.toml", "[tool.pytest.ini_options]\n"),
    ("tox.ini", "[pytest]\n"),
    ("setup.cfg", "[tool:pytest]\n"),
)


def _write(root: Path, name: str, text: str) -> None:
    """Write *text* to ``root/name``."""
    (root / name).write_text(text, encoding="utf-8")


def _locate(root: Path) -> PytestConfigFile:
    """Locate the config with the real pyproject.toml loader."""
    return locate_pytest_config(root, lambda: read_pyproject_tool_tables(root))


def _raising_loader() -> dict[str, object]:
    """A loader that must not be called."""
    raise ValueError("pyproject.toml must not be read")


@pytest.mark.parametrize(("first", "second"), list(itertools.combinations(_ORDERED, 2)))
def test_precedence(
    tmp_path: Path, first: tuple[str, str], second: tuple[str, str]
) -> None:
    """Of two config files, the earlier one in pytest's order wins."""
    _write(tmp_path, *first)
    _write(tmp_path, *second)

    assert _locate(tmp_path).name == first[0]


def test_empty_pytest_toml_wins(tmp_path: Path) -> None:
    """An empty pytest.toml wins over pyproject.toml's ini_options."""
    _write(tmp_path, "pytest.toml", "")
    _write(tmp_path, "pyproject.toml", '[tool.pytest.ini_options]\naddopts = "-x"\n')

    assert _locate(tmp_path) == PytestConfigFile("pytest.toml", {}, False)


def test_pytest_toml_without_pytest_table(tmp_path: Path) -> None:
    """A pytest.toml without a [pytest] table gives an empty table."""
    _write(tmp_path, "pytest.toml", '[other]\nkey = "v"\n')

    assert _locate(tmp_path) == PytestConfigFile("pytest.toml", {}, False)


@pytest.mark.parametrize("name", ["pytest.toml", ".pytest.toml"])
def test_pytest_toml_table(tmp_path: Path, name: str) -> None:
    """The [pytest] table of a dedicated TOML file is returned, native style."""
    _write(tmp_path, name, '[pytest]\ntestpaths = ["t"]\n')

    assert _locate(tmp_path) == PytestConfigFile(name, {"testpaths": ["t"]}, False)


@pytest.mark.parametrize("name", ["pytest.toml", ".pytest.toml"])
def test_invalid_pytest_toml_raises(tmp_path: Path, name: str) -> None:
    """An invalid dedicated TOML file raises ValueError naming it."""
    _write(tmp_path, name, "[pytest\n")

    with pytest.raises(ValueError, match=f"Invalid {name}"):
        _locate(tmp_path)


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("pytest.ini", "[pytest]\n"),
        (".pytest.ini", ""),
        ("tox.ini", "[tox]\n\n[pytest]\naddopts = -x\n"),
        ("setup.cfg", "[tool:pytest]\n"),
    ],
)
def test_ini_winner_is_a_problem(tmp_path: Path, name: str, text: str) -> None:
    """An INI winner gives a problem naming it and where to move it."""
    _write(tmp_path, name, text)

    config = _locate(tmp_path)

    assert config.name == name
    assert config.table == {}
    assert config.problem is not None
    assert name in config.problem
    assert "pyproject.toml" in config.problem
    assert "pytest.toml" in config.problem


@pytest.mark.parametrize(
    "fallback", [("tox.ini", "[pytest]\n"), ("setup.cfg", "[tool:pytest]\n")]
)
@pytest.mark.parametrize(
    ("pyproject", "expected"),
    [
        ("[tool.pytest.ini_options]\n", "pyproject.toml"),
        ('[tool.pytest]\ntestpaths = ["t"]\n', "pyproject.toml"),
        ("[tool.pytest]\n", None),
        ('[tool.other]\nkey = "v"\n', None),
    ],
)
def test_fallback_only_without_pyproject_table(
    tmp_path: Path, fallback: tuple[str, str], pyproject: str, expected: str | None
) -> None:
    """tox.ini / setup.cfg count only when pyproject.toml has no pytest table."""
    _write(tmp_path, *fallback)
    _write(tmp_path, "pyproject.toml", pyproject)

    assert _locate(tmp_path).name == (expected or fallback[0])


def test_ini_options_is_ini_style(tmp_path: Path) -> None:
    """[tool.pytest.ini_options] is returned as INI style."""
    _write(tmp_path, "pyproject.toml", '[tool.pytest.ini_options]\ntestpaths = "t"\n')

    assert _locate(tmp_path) == PytestConfigFile(
        "pyproject.toml", {"testpaths": "t"}, True
    )


def test_native_wins_over_empty_ini_options(tmp_path: Path) -> None:
    """A non-empty [tool.pytest] wins over an empty ini_options."""
    _write(
        tmp_path,
        "pyproject.toml",
        '[tool.pytest]\ntestpaths = ["t"]\n\n[tool.pytest.ini_options]\n',
    )

    assert _locate(tmp_path) == PytestConfigFile(
        "pyproject.toml", {"testpaths": ["t"]}, False
    )


def test_both_tables_is_a_problem(tmp_path: Path) -> None:
    """Both pytest tables non-empty is a problem."""
    _write(
        tmp_path,
        "pyproject.toml",
        '[tool.pytest]\ntestpaths = ["t"]\n\n'
        '[tool.pytest.ini_options]\naddopts = "-x"\n',
    )

    config = _locate(tmp_path)

    assert config.name == "pyproject.toml"
    assert config.table == {}
    assert config.problem is not None
    assert "[tool.pytest.ini_options]" in config.problem


def test_no_config(tmp_path: Path) -> None:
    """No config anywhere gives no file."""
    assert _locate(tmp_path) == PytestConfigFile(None, {}, False)


@pytest.mark.parametrize(
    "name", ["pytest.toml", ".pytest.toml", "pytest.ini", ".pytest.ini"]
)
def test_dedicated_file_skips_pyproject(tmp_path: Path, name: str) -> None:
    """With a dedicated file, pyproject.toml's loader is never called."""
    _write(tmp_path, name, "")

    assert locate_pytest_config(tmp_path, _raising_loader).name == name
