"""Locate the file pytest reads its config from, as pytest 9 does for TOML.

The first match wins and files are never merged: ``pytest.toml`` >
``.pytest.toml`` > ``pytest.ini`` > ``.pytest.ini`` (these four win even
when empty) > ``pyproject.toml`` with a pytest table > ``tox.ini [pytest]``
> ``setup.cfg [tool:pytest]``.  INI files are not parsed; when one wins, the
result carries a user-facing ``problem`` instead of a table.
"""

import os
import tomllib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from mcp_tools_py.utils.file_utils import read_file

# pytest reads the first of these that exists, even when empty, before pyproject.toml.
DEDICATED_FILES = ("pytest.toml", ".pytest.toml", "pytest.ini", ".pytest.ini")

# Read by pytest only when pyproject.toml has no pytest section: file, section header.
_FALLBACK_FILES = (("tox.ini", "[pytest]"), ("setup.cfg", "[tool:pytest]"))

# The config files whose pytest table mcp-tools-py reads.
TOML_CONFIG_FILES = ("pytest.toml", ".pytest.toml", "pyproject.toml")

BOTH_TABLES_PROBLEM = (
    "pyproject.toml has both [tool.pytest] and [tool.pytest.ini_options], "
    "which pytest rejects; keep only one"
)


def _ini_problem(name: str) -> str:
    """Return the message for an INI config file that wins.

    Args:
        name: The INI file pytest reads.

    Returns:
        A message naming the file and where to move its config.
    """
    return (
        f"pytest config is in {name}, which mcp-tools-py does not read; "
        "move it into pyproject.toml (recommended) or pytest.toml"
    )


@dataclass(frozen=True)
class PytestConfigFile:
    """The file pytest reads its config from, and its pytest table.

    Attributes:
        name: The file pytest reads; None when no file has pytest config.
        table: Its pytest table; ``{}`` for an INI file or a problem.
        ini_style: True only for ``[tool.pytest.ini_options]``.
        problem: User-facing message when the config is not read: an INI
            file wins, or pyproject.toml has both pytest tables.
    """

    name: str | None
    table: dict[str, object]
    ini_style: bool
    problem: str | None = None


def _fallback_file(root: Path) -> str | None:
    """Find the ``tox.ini`` / ``setup.cfg`` that has a pytest section.

    Args:
        root: The project root.

    Returns:
        The file name, or None when neither has one.  An ``OSError`` from
        reading an existing file propagates.
    """
    for name, header in _FALLBACK_FILES:
        path = root / name
        if os.path.isfile(path) and any(
            line.strip() == header for line in read_file(path).splitlines()
        ):
            return name
    return None


def _load_toml(path: Path) -> dict[str, object]:
    """Parse a dedicated TOML config file.

    Args:
        path: The file to parse.

    Returns:
        The parsed data.

    Raises:
        ValueError: If the file is not valid TOML; the message names it.
    """
    with open(path, "rb") as f:
        try:
            return tomllib.load(f)
        except tomllib.TOMLDecodeError as exc:
            raise ValueError(f"Invalid {path.name}: {exc}") from exc


def locate_pytest_config(
    root: Path, load_tool_tables: Callable[[], dict[str, object]]
) -> PytestConfigFile:
    """Find the file pytest reads its config from, and its pytest table.

    Args:
        root: The project root.
        load_tool_tables: Returns pyproject.toml's ``[tool]`` tables.  Called
            only when no dedicated file exists, so an invalid pyproject.toml
            next to a winning dedicated file is never parsed, as in pytest.
            Its ``ValueError`` / ``OSError`` propagates.

    Returns:
        The winning file; ``PytestConfigFile(None, {}, False)`` when no file
        has pytest config.  A ``ValueError`` propagates when ``pytest.toml``
        / ``.pytest.toml`` is not valid TOML, an ``OSError`` when a config
        file can't be read.
    """
    for name in DEDICATED_FILES:
        path = root / name
        if not os.path.isfile(path):
            continue
        if name.endswith(".toml"):
            table = _load_toml(path).get("pytest")
            return PytestConfigFile(
                name, table if isinstance(table, dict) else {}, False
            )
        return PytestConfigFile(name, {}, False, _ini_problem(name))

    tool_tables = load_tool_tables()
    pytest_table = tool_tables.get("pytest")
    if not isinstance(pytest_table, dict):
        pytest_table = {}
    ini = pytest_table.get("ini_options")
    if not isinstance(ini, dict):
        ini = None
    native = {k: v for k, v in pytest_table.items() if k != "ini_options"}
    if ini and native:
        return PytestConfigFile("pyproject.toml", {}, False, BOTH_TABLES_PROBLEM)
    if ini is not None or native:
        # A non-empty [tool.pytest] wins over an empty ini_options.
        return PytestConfigFile("pyproject.toml", native or ini or {}, not native)

    fallback = _fallback_file(root)
    if fallback:
        return PytestConfigFile(fallback, {}, False, _ini_problem(fallback))
    return PytestConfigFile(None, {}, False)
