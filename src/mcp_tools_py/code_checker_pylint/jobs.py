"""Size pylint's ``--jobs`` like pytest's ``-n auto``, unless the run sets it.

Precedence: ``--jobs`` / ``-j`` in extra_args, then ``jobs`` in the project's
pyproject.toml, then ``pylint_workers`` in config.toml, then ``auto``.
"""

import re
from pathlib import Path

from mcp_tools_py.utils.cpu_workers import (
    load_based_count,
    read_workers_setting,
    workers_line,
)
from mcp_tools_py.utils.project_config import read_pyproject_tool_tables

_KEY = "pylint_workers"
_AUTO_CAP = 4
_JOBS_FLAG = re.compile(r"--j(?:o(?:bs?)?)?(?:=(?P<long>.*))?|-j(?P<short>.*)")


def _jobs_in_extra_args(extra_args: list[str] | None) -> str | None:
    """The value of the last ``--jobs`` / ``-j`` in *extra_args*.

    Matches ``--jobs N``, ``--jobs=N``, the prefixes ``--j``, ``--jo`` and
    ``--job`` (argparse abbreviations), ``-j N`` and ``-jN``.

    Args:
        extra_args: The caller's pylint arguments.

    Returns:
        The value as given (empty when the flag ends the list), or None when
        no such flag is present.
    """
    args = extra_args or []
    found: str | None = None
    for i, arg in enumerate(args):
        match = _JOBS_FLAG.fullmatch(arg)
        if not match:
            continue
        value = match["long"] if match["long"] is not None else (match["short"] or None)
        found = (
            value if value is not None else (args[i + 1] if i + 1 < len(args) else "")
        )
    return found


def _jobs_in_pyproject(project_dir: str) -> str | None:
    """The ``jobs`` pylint reads from the project's pyproject.toml.

    pylint reads ``jobs`` directly under ``[tool.pylint]`` and inside any
    ``[tool.pylint.*]`` sub-table.

    Args:
        project_dir: The project directory.

    Returns:
        The value as text, or None when unset or pyproject.toml is unreadable.
    """
    try:
        tools = read_pyproject_tool_tables(Path(project_dir))
    except (ValueError, OSError):
        return None
    pylint = tools.get("pylint")
    if not isinstance(pylint, dict):
        return None
    if "jobs" in pylint and not isinstance(pylint["jobs"], dict):
        return str(pylint["jobs"])
    for table in pylint.values():
        if isinstance(table, dict) and "jobs" in table:
            return str(table["jobs"])
    return None


def resolve_pylint_jobs(
    project_dir: str, extra_args: list[str] | None
) -> tuple[str | None, str]:
    """Decide pylint's ``--jobs`` for one run; never raises.

    An explicit choice in extra_args or pyproject.toml adds no argument and
    never samples the CPU. ``auto`` caps the load-based count at 4.

    Args:
        project_dir: The project directory.
        extra_args: The caller's pylint arguments.

    Returns:
        ``(jobs_arg, note)``: the ``--jobs=N`` argument to add, or None, and
        the ``workers: ...`` line of the run.
    """
    setting = read_workers_setting(_KEY)
    value = _jobs_in_extra_args(extra_args)
    if value is not None:
        return None, workers_line(setting, f"--jobs={value}", "extra_args")
    value = _jobs_in_pyproject(project_dir)
    if value is not None:
        return None, workers_line(setting, f"jobs = {value}", "pyproject.toml")
    if setting.value == "all":
        return "--jobs=0", workers_line(setting, "all CPUs", "all, config.toml")
    if isinstance(setting.value, int):
        count, reason = setting.value, "config.toml"
    else:
        auto_count, reason = load_based_count()
        if auto_count is None:
            return None, workers_line(setting, "pylint default", reason)
        count = min(auto_count, _AUTO_CAP)
    jobs = max(count, 1)
    shown = "serial" if jobs == 1 else str(jobs)
    return f"--jobs={jobs}", workers_line(setting, shown, reason)
