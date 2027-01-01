"""Size pytest-xdist's `-n auto` from [mcp_tools_py] pytest_workers in ~/.mcp_coder/config.toml."""

import os
from dataclasses import dataclass

from mcp_tools_py.code_checker_pytest.pytest_config import (
    EffectiveConfig,
    OptionValue,
)
from mcp_tools_py.utils.cpu_workers import (
    WorkersSetting,
    load_based_count,
    read_workers_setting,
    workers_line,
)
from mcp_tools_py.utils.pytest_config_file import TOML_CONFIG_FILES

ENV_KEY = "PYTEST_XDIST_AUTO_NUM_WORKERS"
_KEY = "pytest_workers"
_AUTO_VALUES = ("auto", "logical")
_AUTO_ONLY = f"{_KEY} applies to -n auto only"
_XDIST_DEFAULT = "xdist default"


@dataclass(frozen=True)
class WorkersPlan:
    """How one pytest run is sized.

    Attributes:
        env: The env vars to pass to run_tests: the caller's dict unchanged,
            or a copy with ``ENV_KEY`` set.
        serial: The resolved or pre-set worker count is 0.
        note: The ``workers: ...`` line, or None.
    """

    env: dict[str, str] | None
    serial: bool
    note: str | None


def _is_env_key(key: str) -> bool:
    """Whether *key* names ``ENV_KEY``; case-insensitively on Windows.

    Args:
        key: An env var name from the caller.

    Returns:
        True when the subprocess would see it as ``ENV_KEY``.
    """
    return key == ENV_KEY or (os.name == "nt" and key.upper() == ENV_KEY)


def _preset(env_vars: dict[str, str] | None) -> str:
    """The run's pre-set ``ENV_KEY``: the caller's value wins over the server's.

    Args:
        env_vars: The caller's env vars, if any.

    Returns:
        The caller's last matching value, else the server's; ``""`` when unset.
    """
    value = os.environ.get(ENV_KEY, "")
    for key, env_value in (env_vars or {}).items():
        if _is_env_key(key):
            value = env_value
    return value


def _with_count(env_vars: dict[str, str] | None, count: int) -> dict[str, str]:
    """A copy of *env_vars* with ``ENV_KEY`` set to *count*, in one spelling.

    Args:
        env_vars: The caller's env vars, if any; never mutated.
        count: The worker count.

    Returns:
        The caller's other keys plus ``ENV_KEY``.
    """
    env = {k: v for k, v in (env_vars or {}).items() if not _is_env_key(k)}
    env[ENV_KEY] = str(count)
    return env


def _shown(count: int) -> str:
    """How a worker count is shown on the workers: line.

    Args:
        count: The worker count.

    Returns:
        ``serial`` for 0, else the number.
    """
    return "serial" if count == 0 else str(count)


def _not_auto_note(n: OptionValue | None, setting: WorkersSetting) -> str | None:
    """The line for a run without ``-n auto``: only when the config is set.

    Args:
        n: The effective ``-n``, if any; not ``auto`` / ``logical``.
        setting: The pytest_workers setting.

    Returns:
        The line explaining that pytest_workers does not apply, or None.
    """
    if not setting.in_config:
        return None
    if n is None:
        return workers_line(setting, "no -n", _AUTO_ONLY)
    shown = "serial" if n.value == "0" else n.value
    # An addopts source is named with "addopts"; others as they are.
    addopts_sources = (*TOML_CONFIG_FILES, "-o")
    source = f"{n.source} addopts" if n.source in addopts_sources else n.source
    return workers_line(setting, shown, f"-n {n.value} from {source}", _AUTO_ONLY)


def _preset_plan(
    preset: str, setting: WorkersSetting, env_vars: dict[str, str] | None
) -> WorkersPlan:
    """The plan when ``ENV_KEY`` is already set: xdist reads it as it is.

    Args:
        preset: The non-empty pre-set value.
        setting: The pytest_workers setting.
        env_vars: The caller's env vars, passed on unchanged.

    Returns:
        The plan reporting the pre-set value.
    """
    try:
        count = int(preset)
    except ValueError:
        reason = f'{ENV_KEY}="{preset}" is not an integer'
        return WorkersPlan(
            env_vars, False, workers_line(setting, _XDIST_DEFAULT, reason)
        )
    return WorkersPlan(
        env_vars, count == 0, workers_line(setting, _shown(count), ENV_KEY)
    )


def _auto_count(setting: WorkersSetting) -> tuple[int | None, str]:
    """The worker count for ``-n auto`` from the setting, sampling the CPU load.

    Args:
        setting: The pytest_workers setting.

    Returns:
        ``(count, reason)``; count is None when xdist's default applies.
    """
    if setting.value == "all":
        return None, "all, config.toml"
    if isinstance(setting.value, int):
        return setting.value, "config.toml"
    return load_based_count()


def resolve_workers(
    effective: EffectiveConfig, env_vars: dict[str, str] | None
) -> WorkersPlan:
    """Decide what ``-n auto`` means for one run; never raises.

    The command line is never changed: a count reaches xdist through
    ``ENV_KEY`` in a copy of *env_vars*. A value the caller or the server
    already set wins and skips sampling.

    Args:
        effective: The effective config of the call.
        env_vars: The caller's env vars, if any; never mutated.

    Returns:
        The env for run_tests, whether the run is serial, and the line.
    """
    setting = read_workers_setting(_KEY)
    n = effective.n
    if n is None or n.value not in _AUTO_VALUES:
        return WorkersPlan(env_vars, False, _not_auto_note(n, setting))
    preset = _preset(env_vars)
    if preset:
        return _preset_plan(preset, setting, env_vars)
    count, reason = _auto_count(setting)
    if count is None:
        return WorkersPlan(
            env_vars, False, workers_line(setting, _XDIST_DEFAULT, reason)
        )
    return WorkersPlan(
        _with_count(env_vars, count),
        count == 0,
        workers_line(setting, _shown(count), reason),
    )
