"""Tests for the CPU sampler in cpu_workers.py: math, median and the raw wrapper."""

import sys
from collections.abc import Iterator
from fractions import Fraction
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from mcp_tools_py.utils import cpu_workers
from mcp_tools_py.utils.cpu_workers import (
    SystemTimes,
    idle_fraction,
    load_based_count,
    sample_idle,
    workers_for,
)
from mcp_tools_py.utils.cpu_workers import (
    _get_system_times as real_get_system_times,
)
from mcp_tools_py.utils.cpu_workers import _sampled_os as real_sampled_os

# user nice system idle iowait irq softirq steal guest guest_nice
_STAT_10 = "cpu  100 20 30 400 50 6 7 8 900 1000\ncpu0 1 1 1 1 1 1 1 1 1 1\n"


def _fake_proc_stat(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, text: str | None
) -> None:
    """Point _PROC_STAT at a file holding *text*; None leaves the file missing."""
    path = tmp_path / "stat"
    if text is not None:
        path.write_text(text, encoding="utf-8")
    monkeypatch.setattr(cpu_workers, "_PROC_STAT", path)


def _readings(deltas: list[tuple[int, int, int]]) -> list[SystemTimes]:
    """Cumulative readings from (d_idle, d_kernel, d_user) deltas, starting at 1000."""
    idle, kernel, user = 1000, 5000, 3000
    readings: list[SystemTimes] = [(idle, kernel, user)]
    for d_idle, d_kernel, d_user in deltas:
        idle, kernel, user = idle + d_idle, kernel + d_kernel, user + d_user
        readings.append((idle, kernel, user))
    return readings


def _patch_readings(
    monkeypatch: pytest.MonkeyPatch, readings: list[SystemTimes | None]
) -> None:
    """Make cpu_workers._get_system_times return *readings* in order."""
    iterator: Iterator[SystemTimes | None] = iter(readings)
    monkeypatch.setattr(cpu_workers, "_get_system_times", lambda: next(iterator))


@pytest.mark.parametrize(
    ("logical", "idle", "expected"),
    [
        (24, Fraction(1), 12),
        (24, Fraction(3, 4), 9),
        (24, Fraction(1, 2), 6),
        (24, Fraction(1, 4), 3),
        (24, Fraction(1, 6), 2),
        (24, Fraction(4, 25), 0),
        (24, Fraction(0), 0),
        (24, Fraction(23, 24), 11),
    ],
)
def test_workers_for(logical: int, idle: Fraction, expected: int) -> None:
    assert workers_for(logical, idle) == expected


def test_idle_fraction_normal_delta() -> None:
    before: SystemTimes = (100, 400, 200)
    after: SystemTimes = (130, 460, 240)
    assert idle_fraction(before, after) == Fraction(30, 100)


def test_idle_fraction_zero_total_delta_is_none() -> None:
    reading: SystemTimes = (100, 400, 200)
    assert idle_fraction(reading, reading) is None


def test_sample_idle_median_ignores_burst(monkeypatch: pytest.MonkeyPatch) -> None:
    # Idle fractions per delta: 6/10, 7/10, 0 (burst), 8/10, 9/10 -> median 7/10.
    deltas = [(6, 8, 2), (7, 8, 2), (0, 5, 5), (8, 9, 1), (9, 9, 1)]
    _patch_readings(monkeypatch, list(_readings(deltas)))
    assert sample_idle(interval=0) == Fraction(7, 10)


def test_sample_idle_none_reading_is_none(monkeypatch: pytest.MonkeyPatch) -> None:
    readings: list[SystemTimes | None] = list(_readings([(5, 8, 2)] * 5))
    readings[3] = None
    _patch_readings(monkeypatch, readings)
    assert sample_idle(interval=0) is None


def test_sample_idle_zero_delta_is_none(monkeypatch: pytest.MonkeyPatch) -> None:
    deltas = [(5, 8, 2), (5, 8, 2), (0, 0, 0), (5, 8, 2), (5, 8, 2)]
    _patch_readings(monkeypatch, list(_readings(deltas)))
    assert sample_idle(interval=0) is None


@pytest.mark.parametrize(
    ("after", "expected"),
    [
        ((90, 500, 0), Fraction(0)),
        ((250, 500, 0), Fraction(1)),
    ],
    ids=["idle-steps-back", "idle-exceeds-total"],
)
def test_idle_fraction_is_clamped(after: SystemTimes, expected: Fraction) -> None:
    assert idle_fraction((100, 400, 0), after) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (_STAT_10, (450, 621, 0)),
        ("cpu  100 20 30 400 50 6 7\n", (450, 613, 0)),
        (None, None),
        ("", None),
        ("cpu0 100 20 30 400 50 6 7 8\n", None),
        ("cpu  100 20 30 400 50 6\n", None),
        ("cpu  100 20 30 x 50 6 7 8\n", None),
    ],
    ids=[
        "10-fields",
        "7-fields",
        "missing-file",
        "empty-file",
        "not-cpu-line",
        "6-fields",
        "non-number",
    ],
)
def test_read_proc_stat(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    text: str | None,
    expected: SystemTimes | None,
) -> None:
    _fake_proc_stat(monkeypatch, tmp_path, text)
    assert cpu_workers._read_proc_stat() == expected


@pytest.mark.parametrize(
    ("idle", "expected"),
    [
        (Fraction(1), (12, "auto, Linux, CPU load 0 %")),
        (Fraction(2, 25), (0, "auto, Linux, CPU load 92 %")),
        (None, (None, "auto, Linux, CPU load unavailable")),
    ],
    ids=["idle", "busy", "failed"],
)
def test_load_based_count_on_linux(
    monkeypatch: pytest.MonkeyPatch,
    idle: Fraction | None,
    expected: tuple[int | None, str],
) -> None:
    monkeypatch.setattr(cpu_workers, "_sampled_os", lambda: "Linux")
    monkeypatch.setattr("os.cpu_count", lambda: 24)
    monkeypatch.setattr(cpu_workers, "sample_idle", MagicMock(return_value=idle))
    assert load_based_count() == expected


def test_load_based_count_without_sampling() -> None:
    assert load_based_count() == (None, "auto, no CPU sampling on this OS")


def test_autouse_default_does_not_sample() -> None:
    assert cpu_workers._sampled_os() is None
    assert sample_idle(interval=0) is None


def test_real_sampled_os_matches_platform() -> None:
    expected = {"win32": "Windows", "linux": "Linux"}.get(sys.platform)
    assert real_sampled_os() == expected


@pytest.mark.skipif(sys.platform != "linux", reason="/proc/stat is Linux only")
def test_real_get_system_times_on_linux(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _fake_proc_stat(monkeypatch, tmp_path, _STAT_10)
    assert real_get_system_times() == (450, 621, 0)


@pytest.mark.skipif(sys.platform != "win32", reason="GetSystemTimes is Windows only")
def test_real_get_system_times_on_windows() -> None:
    times = real_get_system_times()
    assert times is not None
    idle, kernel, user = times
    assert all(isinstance(value, int) and value >= 0 for value in times)
    assert kernel >= idle
    assert user >= 0
