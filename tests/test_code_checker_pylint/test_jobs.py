"""Tests for resolve_pylint_jobs(): explicit choices, the setting and auto."""

from collections.abc import Callable
from fractions import Fraction
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from mcp_tools_py.code_checker_pylint.jobs import resolve_pylint_jobs

UserConfig = Callable[[str], Path]
SetIdle = Callable[[Fraction | None], MagicMock]


def _config(value: str) -> str:
    return f"[mcp_tools_py]\npylint_workers = {value}\n"


def _pyproject(project: Path, text: str) -> None:
    (project / "pyproject.toml").write_text(text, encoding="utf-8")


class TestAuto:
    """The default ``auto``: sized from the sampled CPU load."""

    def test_no_sampling_uses_pylint_default(self, tmp_path: Path) -> None:
        assert resolve_pylint_jobs(str(tmp_path), None) == (
            None,
            "workers: pylint default (auto, no CPU sampling on this OS)",
        )

    @pytest.mark.parametrize(
        ("idle", "expected"),
        [
            (Fraction(1), ("--jobs=4", "workers: 4 (auto, Windows, CPU load 0 %)")),
            (
                Fraction(29, 100),
                ("--jobs=3", "workers: 3 (auto, Windows, CPU load 71 %)"),
            ),
            (
                Fraction(8, 100),
                ("--jobs=1", "workers: serial (auto, Windows, CPU load 92 %)"),
            ),
        ],
    )
    def test_windows_sizes_from_load(
        self,
        tmp_path: Path,
        windows: SetIdle,
        idle: Fraction,
        expected: tuple[str, str],
    ) -> None:
        windows(idle)
        assert resolve_pylint_jobs(str(tmp_path), None) == expected

    def test_windows_sampling_failed_uses_pylint_default(
        self, tmp_path: Path, windows: SetIdle
    ) -> None:
        windows(None)
        assert resolve_pylint_jobs(str(tmp_path), None) == (
            None,
            "workers: pylint default (auto, Windows, CPU load unavailable)",
        )

    def test_invalid_setting_falls_back_to_auto(
        self, tmp_path: Path, windows: SetIdle, user_config: UserConfig
    ) -> None:
        windows(Fraction(29, 100))
        user_config(_config('"x"'))
        assert resolve_pylint_jobs(str(tmp_path), None) == (
            "--jobs=3",
            "workers: 3 (auto, Windows, CPU load 71 %; "
            'ignored pylint_workers = "x" in config.toml)',
        )


class TestSetting:
    """``pylint_workers`` in config.toml: ``all`` or an integer."""

    def test_all_uses_pylint_cpu_detection(
        self, tmp_path: Path, user_config: UserConfig
    ) -> None:
        user_config(_config('"all"'))
        assert resolve_pylint_jobs(str(tmp_path), None) == (
            "--jobs=0",
            "workers: all CPUs (all, config.toml)",
        )

    @pytest.mark.parametrize("value", ["0", "1"])
    def test_zero_and_one_are_serial(
        self, tmp_path: Path, user_config: UserConfig, value: str
    ) -> None:
        user_config(_config(value))
        assert resolve_pylint_jobs(str(tmp_path), None) == (
            "--jobs=1",
            "workers: serial (config.toml)",
        )

    def test_integer_is_not_capped(
        self, tmp_path: Path, windows: SetIdle, user_config: UserConfig
    ) -> None:
        sampler = windows(Fraction(1))
        user_config(_config("6"))
        assert resolve_pylint_jobs(str(tmp_path), None) == (
            "--jobs=6",
            "workers: 6 (config.toml)",
        )
        sampler.assert_not_called()


class TestExtraArgs:
    """A ``--jobs`` / ``-j`` of the caller wins and adds no argument."""

    @pytest.mark.parametrize(
        "extra_args",
        [
            ["--jobs", "2"],
            ["--jobs=2"],
            ["--job=2"],
            ["--jo", "2"],
            ["-j", "2"],
            ["-j2"],
        ],
    )
    def test_spellings_detected(
        self, tmp_path: Path, windows: SetIdle, extra_args: list[str]
    ) -> None:
        sampler = windows(Fraction(1))
        assert resolve_pylint_jobs(str(tmp_path), extra_args) == (
            None,
            "workers: --jobs=2 (extra_args)",
        )
        sampler.assert_not_called()

    def test_last_one_wins(self, tmp_path: Path) -> None:
        assert resolve_pylint_jobs(str(tmp_path), ["--jobs=2", "-j", "5"]) == (
            None,
            "workers: --jobs=5 (extra_args)",
        )

    def test_unrelated_args_not_detected(self, tmp_path: Path) -> None:
        assert resolve_pylint_jobs(str(tmp_path), ["--disable=C"]) == (
            None,
            "workers: pylint default (auto, no CPU sampling on this OS)",
        )

    def test_extra_args_win_over_pyproject(self, tmp_path: Path) -> None:
        _pyproject(tmp_path, "[tool.pylint.main]\njobs = 3\n")
        assert resolve_pylint_jobs(str(tmp_path), ["--jobs=2"]) == (
            None,
            "workers: --jobs=2 (extra_args)",
        )


class TestPyproject:
    """``jobs`` in pyproject.toml wins over the setting and auto."""

    def test_sub_table(self, tmp_path: Path, windows: SetIdle) -> None:
        sampler = windows(Fraction(1))
        _pyproject(tmp_path, "[tool.pylint.main]\njobs = 2\n")
        assert resolve_pylint_jobs(str(tmp_path), None) == (
            None,
            "workers: jobs = 2 (pyproject.toml)",
        )
        sampler.assert_not_called()

    def test_plain_key(self, tmp_path: Path) -> None:
        _pyproject(tmp_path, "[tool.pylint]\njobs = 2\n")
        assert resolve_pylint_jobs(str(tmp_path), None) == (
            None,
            "workers: jobs = 2 (pyproject.toml)",
        )

    def test_invalid_toml_treated_as_not_set(self, tmp_path: Path) -> None:
        _pyproject(tmp_path, "[tool.pylint.main\njobs = 2\n")
        assert resolve_pylint_jobs(str(tmp_path), None) == (
            None,
            "workers: pylint default (auto, no CPU sampling on this OS)",
        )

    def test_setting_does_not_override_pyproject(
        self, tmp_path: Path, user_config: UserConfig
    ) -> None:
        user_config(_config("6"))
        _pyproject(tmp_path, "[tool.pylint.main]\njobs = 2\n")
        assert resolve_pylint_jobs(str(tmp_path), None) == (
            None,
            "workers: jobs = 2 (pyproject.toml)",
        )
