"""Size a tool's parallel workers from [mcp_tools_py] in ~/.mcp_coder/config.toml.

Shared by the pytest and pylint sizing: CPU sampling on Windows and Linux, the
config reader for one key, and the ``workers: ...`` note.
"""

import ctypes
import json
import logging
import os
import sys
import time
import tomllib
from dataclasses import dataclass
from fractions import Fraction
from itertools import pairwise
from pathlib import Path
from typing import Literal

from mcp_tools_py.utils.file_utils import read_file
from mcp_tools_py.utils.user_app_data import get_user_app_data_dir

logger = logging.getLogger(__name__)

_SECTION = "mcp_tools_py"
VALID_VALUES_HINT = 'Valid values: "auto", "all", or an integer >= 0 (0 = serial).'
_CONFIG_FILE_HINT = "Fix or remove ~/.mcp_coder/config.toml."
_SAMPLES = 5
_PROC_STAT = Path("/proc/stat")

SystemTimes = tuple[int, int, int]
"""``(idle, kernel, user)``; kernel time includes idle time.

The unit is 100 ns on Windows and clock ticks on Linux, where the total is in
``kernel`` and ``user`` is 0.
"""


@dataclass(frozen=True)
class WorkersSetting:
    """A workers setting as read from config.toml.

    Attributes:
        value: ``"auto"``, ``"all"`` or an integer >= 0; ``"auto"`` on fallback.
        in_config: The key is present, or config.toml is unreadable / invalid.
        problem: Text that follows ``ignored `` on the workers: line, or None.
    """

    value: str | int
    in_config: bool
    problem: str | None


def _config_path() -> Path:
    """Path of the user's config.toml, ``~/.mcp_coder/config.toml``.

    Returns:
        The config file path; it may not exist.
    """
    return get_user_app_data_dir("mcp_coder") / "config.toml"


def _is_valid(value: object) -> bool:
    """Whether *value* is ``"auto"``, ``"all"`` or an integer >= 0 (not a bool).

    Args:
        value: The raw TOML value.

    Returns:
        True when the value is accepted.
    """
    if isinstance(value, str):
        return value in ("auto", "all")
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def read_workers_setting(key: str) -> WorkersSetting:
    """Read ``[mcp_tools_py] <key>`` from config.toml; never raises.

    The file is read on every call. A missing file, section or key gives the
    default ``auto``. An unreadable or invalid file, or an invalid value, also
    gives ``auto``, with a warning logged and the problem recorded.

    Args:
        key: The setting's name, e.g. ``pytest_workers``.

    Returns:
        The setting, its origin and any problem.
    """
    try:
        with open(_config_path(), "rb") as f:
            data = tomllib.load(f)
    except FileNotFoundError:
        return WorkersSetting("auto", False, None)
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        logger.warning("Ignoring config.toml: invalid TOML (%s)", exc)
        return WorkersSetting("auto", True, "config.toml: invalid TOML")
    except (OSError, RuntimeError) as exc:
        logger.warning("Ignoring config.toml: unreadable (%s)", exc)
        return WorkersSetting("auto", True, "config.toml: unreadable")

    section = data.get(_SECTION)
    if not isinstance(section, dict) or key not in section:
        return WorkersSetting("auto", False, None)
    value = section[key]
    if _is_valid(value):
        return WorkersSetting(value, True, None)
    problem = f"{key} = {json.dumps(value, default=str)} in config.toml"
    logger.warning("Ignoring %s; using auto. %s", problem, VALID_VALUES_HINT)
    return WorkersSetting("auto", True, problem)


def workers_verify(key: str) -> tuple[Literal["ok", "warning"], str, str | None]:
    """Report the *key* setting for verify(), without sampling the CPU.

    Args:
        key: The setting's name, e.g. ``pytest_workers``.

    Returns:
        ``(status, message, hint)``: ``"ok"`` with the value and its source,
        or ``"warning"`` with the ignored problem and how to fix it.
    """
    setting = read_workers_setting(key)
    if setting.problem is None:
        source = "config.toml" if setting.in_config else "default"
        return "ok", f"{setting.value} ({source})", None
    hint = VALID_VALUES_HINT if setting.problem.startswith(key) else _CONFIG_FILE_HINT
    return "warning", f"ignored {setting.problem}; using auto", hint


def _sampled_os() -> Literal["Windows", "Linux"] | None:
    """The OS whose CPU load sizing samples: the single platform seam.

    Returns:
        ``"Windows"`` or ``"Linux"``, or None where the CPU is not sampled.
    """
    if sys.platform == "win32":
        return "Windows"
    elif sys.platform == "linux":
        return "Linux"
    else:  # not a trailing return: mypy flags that unreachable on win32
        return None


def _read_proc_stat() -> SystemTimes | None:
    """Read the system-wide CPU times from the ``cpu`` line of ``/proc/stat``.

    iowait counts as idle and steal as busy. The guest fields are left out, as
    user and nice already include them.

    Returns:
        ``(idle, total, 0)`` in clock ticks, or None when the file can't be
        read or parsed.
    """
    try:
        parts = read_file(_PROC_STAT).partition("\n")[0].split()
        if parts[:1] != ["cpu"]:
            return None
        fields = [int(x) for x in parts[1:9]]  # user..steal
    except (OSError, ValueError) as exc:
        logger.debug("Reading %s failed: %s", _PROC_STAT, exc)
        return None
    if len(fields) < 7:  # softirq required, steal optional
        return None
    return fields[3] + fields[4], sum(fields), 0


def _get_system_times() -> SystemTimes | None:
    """Read the system-wide CPU times of the running OS.

    Windows uses kernel32 ``GetSystemTimes``, Linux ``/proc/stat``.

    Returns:
        ``(idle, kernel, user)``, or None on other systems or when the read
        fails.
    """
    if sys.platform == "win32":
        idle, kernel, user = (
            ctypes.c_ulonglong(),
            ctypes.c_ulonglong(),
            ctypes.c_ulonglong(),
        )
        try:
            ok = ctypes.windll.kernel32.GetSystemTimes(
                ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)
            )
        except (OSError, AttributeError, ctypes.ArgumentError) as exc:
            logger.debug("GetSystemTimes failed: %s", exc)
            return None
        if not ok:
            return None
        return idle.value, kernel.value, user.value
    elif sys.platform == "linux":
        return _read_proc_stat()
    else:  # not a trailing return: mypy flags that unreachable on win32
        return None


def idle_fraction(before: SystemTimes, after: SystemTimes) -> Fraction | None:
    """The exact idle share of CPU time between two readings.

    Args:
        before: The earlier reading.
        after: The later reading.

    Returns:
        Idle time over total time, clamped to 0-1 because Linux counters can
        step back slightly, or None when no time elapsed.
    """
    d_idle = after[0] - before[0]
    d_total = (after[1] - before[1]) + (after[2] - before[2])
    if d_total <= 0:
        return None
    return min(max(Fraction(d_idle, d_total), Fraction(0)), Fraction(1))


def sample_idle(interval: float = 0.1) -> Fraction | None:
    """Sample the CPU idle share as the exact median of five intervals.

    Args:
        interval: Seconds to sleep between readings.

    Returns:
        The median idle fraction, or None when any reading or interval fails.
    """
    first = _get_system_times()
    if first is None:
        return None
    readings = [first]
    for _ in range(_SAMPLES):
        time.sleep(interval)
        reading = _get_system_times()
        if reading is None:
            return None
        readings.append(reading)
    fractions: list[Fraction] = []
    for before, after in pairwise(readings):
        fraction = idle_fraction(before, after)
        if fraction is None:
            return None
        fractions.append(fraction)
    return sorted(fractions)[_SAMPLES // 2]


def workers_for(logical: int, idle: Fraction) -> int:
    """Worker count for *logical* CPUs at idle share *idle*: half the idle CPUs.

    Args:
        logical: Number of logical CPUs.
        idle: Idle share of CPU time, between 0 and 1.

    Returns:
        ``floor(logical * idle / 2)``, or 0 (serial) when that is below 2.
    """
    n = (logical * idle.numerator) // (2 * idle.denominator)
    return n if n >= 2 else 0


def load_based_count() -> tuple[int | None, str]:
    """The ``auto`` worker count: sized from the CPU load on Windows and Linux.

    Returns:
        ``(count, reason)``; count is None on other systems or when the load or
        the CPU count is unavailable, so the tool's default applies.
    """
    name = _sampled_os()
    if name is None:
        return None, "auto, no CPU sampling on this OS"
    idle, logical = sample_idle(), os.cpu_count()
    if idle is None or logical is None:
        return None, f"auto, {name}, CPU load unavailable"
    load = round(100 * (1 - idle))
    return workers_for(logical, idle), f"auto, {name}, CPU load {load} %"


def workers_line(setting: WorkersSetting, shown: str, *reasons: str) -> str:
    """Render the ``workers:`` line, with the setting's problem appended.

    Args:
        setting: The workers setting.
        shown: What the run uses, e.g. ``3``, ``serial`` or ``xdist default``.
        reasons: Why, in order.

    Returns:
        ``workers: <shown> (<reasons>[; ignored <problem>])``.
    """
    parts = [*reasons]
    if setting.problem:
        parts.append(f"ignored {setting.problem}")
    return f"workers: {shown} ({'; '.join(parts)})"
