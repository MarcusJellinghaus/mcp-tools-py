"""Collect tests under pytest and write each test's marker names as JSON.

Usage: collect_markers.py OUT_FILE [PYTEST_ARG ...]
Run by absolute path with cwd = the project directory.

Standard library and pytest only — see the package docstring for why.
"""

import json
import os
import sys
from typing import Any

_marks: dict[str, list[str]] = {}


def pytest_collection_finish(session: Any) -> None:
    """Record the marker names of every selected item.

    A pytest hook: runs after deselection, so `session.items` holds only the
    tests the run would execute. `iter_markers` includes class-level and
    `pytestmark` markers.

    Args:
        session: The pytest session.
    """
    for item in session.items:
        _marks[item.nodeid] = sorted({mark.name for mark in item.iter_markers()})


def main(argv: list[str]) -> int:
    """Run the collection, write `_marks` to argv[1]; return pytest's exit code.

    Args:
        argv: Full argument vector: script path, output file, pytest arguments.

    Returns:
        pytest's exit code, or 4 (usage error) when no output file is given.
    """
    if len(argv) < 2:
        print("usage: collect_markers.py OUT_FILE [PYTEST_ARG ...]", file=sys.stderr)
        return 4
    # Running by path puts this script's directory first; `python -m pytest`
    # puts the project directory there instead, so imports resolve alike.
    sys.path[0] = os.getcwd()
    import pytest  # pylint: disable=import-outside-toplevel

    code = pytest.main(
        [*argv[2:], "--collect-only", "-q"], plugins=[sys.modules[__name__]]
    )
    with open(argv[1], "w", encoding="utf-8") as out:
        json.dump(_marks, out)
    return int(code)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
