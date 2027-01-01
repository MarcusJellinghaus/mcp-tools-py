"""Shared test utilities and fixtures."""

import os
from collections.abc import Callable, Iterator
from fractions import Fraction
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_tools_py.utils.environment_info import (
    PROBED_MODULES,
    EnvironmentInfo,
    get_environment_info,
)
from mcp_tools_py.utils.python_environment import PythonEnvironment
from mcp_tools_py.utils.subprocess_runner import CommandResult
from mcp_tools_py.utils.tool_context import CONSOLE_SCRIPT_TOOLS, ToolContext
from tests.test_tool_availability._helpers import _dummy_python

_GET_ENVIRONMENT_INFO = "mcp_tools_py.utils.tool_context.get_environment_info"
_WORKERS = "mcp_tools_py.utils.cpu_workers"
_NO_USER_CONFIG = Path(__file__).parent / "_no_user_config" / "config.toml"


def make_command_result(
    return_code: int = 0,
    stdout: str = "",
    stderr: str = "",
    execution_error: str | None = None,
    timed_out: bool = False,
) -> CommandResult:
    """Helper to build a CommandResult for mocking."""
    return CommandResult(
        return_code=return_code,
        stdout=stdout,
        stderr=stderr,
        timed_out=timed_out,
        execution_error=execution_error,
    )


def make_environment_info(
    version: str = "3.11.9",
    distributions: dict[str, str] | None = None,
    **importable: bool,
) -> EnvironmentInfo:
    """Build a successful probe result, importable unless stated otherwise.

    Args:
        version: Python version the probe reports.
        distributions: Lowercased distribution name -> installed version.
            None reports pytest-json-report installed, so pytest runs are not
            refused; an explicit ``{}`` reports nothing installed.
        importable: Per-module overrides of the default "yes, importable".

    Returns:
        An EnvironmentInfo with no error.
    """
    reported = dict.fromkeys(PROBED_MODULES, True)
    reported.update(importable)
    return EnvironmentInfo(
        version=version,
        sys_path=(),
        distributions=(
            {"pytest-json-report": "1.5.0"} if distributions is None else distributions
        ),
        importable=reported,
    )


@pytest.fixture
def tool_context(tmp_path: Path) -> Iterator[ToolContext]:
    """A ToolContext over a tmp_path environment where every tool is available.

    Console-script availability is a real filesystem check against the pinned
    script directory, so a test makes one unavailable by deleting its binary.
    Both `environment` and `tool_environment` point at that one directory, so
    deleting a binary once is enough whichever of the two the tool reads.
    Module availability is answered by the patched probe.
    """
    interpreter = _dummy_python(tmp_path, *sorted(CONSOLE_SCRIPT_TOOLS))
    project_dir = tmp_path / "project"
    project_dir.mkdir()
    environment = PythonEnvironment(Path(interpreter))
    context = ToolContext(
        project_dir=project_dir,
        environment=environment,
        tool_environment=environment,
    )
    with patch(_GET_ENVIRONMENT_INFO, return_value=make_environment_info()):
        yield context


@pytest.fixture
def all_modules_importable() -> Iterator[MagicMock]:
    """Answer every module-tool availability question yes, without probing."""
    with patch(_GET_ENVIRONMENT_INFO, return_value=make_environment_info()) as patched:
        yield patched


@pytest.fixture
def side_effect_package(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, Path]:
    """A fake package that writes into its working directory when imported.

    `fake_pkg` is importable from PYTHONPATH and the test runs inside a fake
    project directory, so a probe that inherits the working directory leaves
    `marker.txt` there.

    Returns:
        `(fake_project, cwd_record)` — the directory that must stay untouched,
        and the absolute file the import writes its working directory to.
    """
    package = tmp_path / "fake_pkg"
    (package / "sub").mkdir(parents=True)
    (package / "sub" / "__init__.py").write_text("", encoding="utf-8")
    (package / "thing.py").write_text(
        "def thing() -> int:\n    return 42\n", encoding="utf-8"
    )
    cwd_record = tmp_path / "cwd.txt"
    (package / "__init__.py").write_text(
        "import os, pathlib\n"
        "pathlib.Path('marker.txt').write_text('x', encoding='utf-8')\n"
        f"pathlib.Path({str(cwd_record)!r}).write_text(os.getcwd(), encoding='utf-8')\n",
        encoding="utf-8",
    )
    fake_project = tmp_path / "fake_project"
    fake_project.mkdir()
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    monkeypatch.chdir(fake_project)
    return fake_project, cwd_record


@pytest.fixture(autouse=True)
def _clear_virtual_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep a VIRTUAL_ENV inherited from the shell or CI out of every test.

    PythonToolkit builds its project environment from VIRTUAL_ENV when set;
    tests that need it set it explicitly.
    """
    monkeypatch.delenv("VIRTUAL_ENV", raising=False)


@pytest.fixture(autouse=True)
def _clear_pytest_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep PYTEST* variables from CI or the outer run out of these tests.

    PYTEST_CURRENT_TEST is set again by pytest for each test phase; it does not
    affect selection.
    """
    for name in [n for n in os.environ if n.upper().startswith("PYTEST")]:
        monkeypatch.delenv(name)


@pytest.fixture(autouse=True)
def _clear_environment_info_cache() -> Iterator[None]:
    """Keep the process-wide probe cache from leaking between tests.

    The lru_cache lives on the module, not on any server, and an xdist worker
    runs many modules per process.
    """
    get_environment_info.cache_clear()
    yield
    get_environment_info.cache_clear()


@pytest.fixture(autouse=True)
def _isolate_cpu_workers(monkeypatch: pytest.MonkeyPatch) -> None:
    """Never read the developer's config.toml or sample the real CPU, for every tool.

    These are only called inside cpu_workers, so one patch target isolates
    every tool's worker sizing.
    """
    monkeypatch.setattr(f"{_WORKERS}._config_path", lambda: _NO_USER_CONFIG)
    monkeypatch.setattr(f"{_WORKERS}._sampled_os", lambda: None)
    monkeypatch.setattr(f"{_WORKERS}._get_system_times", lambda: None)


@pytest.fixture
def windows(
    monkeypatch: pytest.MonkeyPatch,
) -> Callable[[Fraction | None], MagicMock]:
    """Pretend to be Windows with 24 logical CPUs; the call sets the sampled idle.

    The default sampled idle share is 1/2. Calling the returned function
    replaces it and returns the sampler mock.
    """
    monkeypatch.setattr(f"{_WORKERS}._sampled_os", lambda: "Windows")
    monkeypatch.setattr(f"{_WORKERS}.os.cpu_count", lambda: 24)

    def set_idle(idle: Fraction | None) -> MagicMock:
        sampler = MagicMock(return_value=idle)
        monkeypatch.setattr(f"{_WORKERS}.sample_idle", sampler)
        return sampler

    set_idle(Fraction(1, 2))
    return set_idle


@pytest.fixture
def user_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Callable[[str], Path]:
    """Write a config.toml under tmp_path and point the loader at it.

    Call the returned function again to change the file's contents.
    """
    path = tmp_path / "user_config" / "config.toml"
    path.parent.mkdir()
    monkeypatch.setattr(f"{_WORKERS}._config_path", lambda: path)

    def write(text: str) -> Path:
        path.write_text(text, encoding="utf-8")
        return path

    return write
