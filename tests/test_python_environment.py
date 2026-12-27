"""Tests for the PythonEnvironment value object."""

import os
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from mcp_tools_py.utils.python_environment import PythonEnvironment


def _make_venv(tmp_path: Path, is_windows: bool) -> Path:
    """Create a venv layout for the given platform and return its interpreter."""
    sub = "Scripts" if is_windows else "bin"
    exe = "python.exe" if is_windows else "python"
    bin_dir = tmp_path / sub
    bin_dir.mkdir(exist_ok=True)
    interpreter = bin_dir / exe
    interpreter.write_text("")
    return interpreter


class TestResolve:
    """Test PythonEnvironment.resolve."""

    @pytest.mark.parametrize("is_windows", [True, False])
    def test_venv_path_wins_over_python_executable(
        self, tmp_path: Path, is_windows: bool
    ) -> None:
        """venv_path takes precedence and picks the platform's venv layout."""
        interpreter = _make_venv(tmp_path, is_windows)

        with patch("mcp_tools_py.utils.python_environment._IS_WINDOWS", is_windows):
            env = PythonEnvironment.resolve(
                python_executable=str(tmp_path / "ignored" / "python"),
                venv_path=str(tmp_path),
            )

        assert env.interpreter == interpreter

    def test_venv_path_missing_python_raises(self, tmp_path: Path) -> None:
        """A venv without an interpreter fails, naming --venv-path."""
        with pytest.raises(FileNotFoundError, match="--venv-path"):
            PythonEnvironment.resolve(venv_path=str(tmp_path / "empty"))

    def test_python_executable_used_verbatim(self, tmp_path: Path) -> None:
        """An existing python_executable is used as given."""
        interpreter = tmp_path / "python"
        interpreter.write_text("")

        env = PythonEnvironment.resolve(python_executable=str(interpreter))

        assert env.interpreter == interpreter

    def test_python_executable_missing_raises(self, tmp_path: Path) -> None:
        """A path that neither exists nor is on PATH fails, naming the flag."""
        missing = tmp_path / "missing" / "python3.11"

        with pytest.raises(FileNotFoundError, match="--python-executable"):
            PythonEnvironment.resolve(python_executable=str(missing))

    def test_bare_name_resolved_on_path(self) -> None:
        """A name without a directory part is looked up on PATH."""
        with patch(
            "mcp_tools_py.utils.python_environment.shutil.which",
            return_value="/usr/bin/python3",
        ) as mock_which:
            env = PythonEnvironment.resolve(python_executable="python3")

        assert env.interpreter == Path("/usr/bin/python3")
        mock_which.assert_called_once_with("python3")

    def test_sys_executable_fallback(self) -> None:
        """With neither argument set, the current interpreter is used."""
        env = PythonEnvironment.resolve()

        assert env.interpreter == Path(sys.executable)


class TestSource:
    """Test how PythonEnvironment records where its interpreter came from."""

    def test_venv_path_source(self, tmp_path: Path) -> None:
        """--venv-path is recorded as the source, not found via PATH."""
        _make_venv(tmp_path, os.name == "nt")

        env = PythonEnvironment.resolve(venv_path=str(tmp_path))

        assert env.source == "--venv-path"
        assert env.via_path is False

    def test_python_executable_source(self, tmp_path: Path) -> None:
        """An existing --python-executable path is recorded as given."""
        interpreter = tmp_path / "python"
        interpreter.write_text("")

        env = PythonEnvironment.resolve(python_executable=str(interpreter))

        assert env.source == "--python-executable"
        assert env.via_path is False

    def test_bare_name_found_via_path(self) -> None:
        """A bare name found by shutil.which is marked as found via PATH."""
        with patch(
            "mcp_tools_py.utils.python_environment.shutil.which",
            return_value="/usr/bin/python3",
        ):
            env = PythonEnvironment.resolve(python_executable="python3")

        assert env.source == "--python-executable"
        assert env.via_path is True

    def test_sys_executable_source(self) -> None:
        """With neither argument set, sys.executable is the source."""
        env = PythonEnvironment.resolve()

        assert env.source == "sys.executable"
        assert env.via_path is False

    def test_equality_ignores_source_and_via_path(self) -> None:
        """Equality and hashing use only the interpreter."""
        path = Path("/some/env/bin/python")
        plain = PythonEnvironment(path)
        annotated = PythonEnvironment(path, source="x", via_path=True)

        assert plain == annotated
        assert hash(plain) == hash(annotated)

    def test_positional_construction_defaults(self) -> None:
        """Direct construction leaves source unset and via_path False."""
        env = PythonEnvironment(Path("/some/env/bin/python"))

        assert env.source is None
        assert env.via_path is False


class TestBinDir:
    """Test PythonEnvironment.bin_dir."""

    def test_bin_dir_is_interpreter_parent(self) -> None:
        """bin_dir is the directory holding the interpreter."""
        env = PythonEnvironment(interpreter=Path("/some/env/bin/python"))

        assert env.bin_dir == Path("/some/env/bin")

    def test_windows_base_install_uses_scripts(self, tmp_path: Path) -> None:
        """A Windows base install keeps its console scripts in <prefix>/Scripts."""
        (tmp_path / "Scripts").mkdir()
        env = PythonEnvironment(interpreter=tmp_path / "python.exe")

        with patch("mcp_tools_py.utils.python_environment._IS_WINDOWS", True):
            assert env.bin_dir == tmp_path / "Scripts"

    def test_windows_venv_stays_in_scripts(self, tmp_path: Path) -> None:
        """In a Windows venv the interpreter's own Scripts dir is bin_dir."""
        interpreter = _make_venv(tmp_path, is_windows=True)
        env = PythonEnvironment(interpreter=interpreter)

        with patch("mcp_tools_py.utils.python_environment._IS_WINDOWS", True):
            assert env.bin_dir == interpreter.parent

    def test_windows_without_scripts_dir_is_parent(self, tmp_path: Path) -> None:
        """Without a Scripts subdirectory, bin_dir stays the interpreter's dir."""
        env = PythonEnvironment(interpreter=tmp_path / "python.exe")

        with patch("mcp_tools_py.utils.python_environment._IS_WINDOWS", True):
            assert env.bin_dir == tmp_path

    def test_posix_ignores_scripts_dir(self, tmp_path: Path) -> None:
        """On POSIX a Scripts subdirectory next to the interpreter is not used."""
        (tmp_path / "Scripts").mkdir()
        env = PythonEnvironment(interpreter=tmp_path / "python")

        with patch("mcp_tools_py.utils.python_environment._IS_WINDOWS", False):
            assert env.bin_dir == tmp_path


class TestBinary:
    """Test PythonEnvironment.binary."""

    def test_binary_found(self, tmp_path: Path) -> None:
        """An existing console script next to the interpreter is returned."""
        suffix = ".exe" if os.name == "nt" else ""
        script = tmp_path / f"ruff{suffix}"
        script.write_text("")
        env = PythonEnvironment(interpreter=tmp_path / "python")

        assert env.binary("ruff") == script

    def test_binary_missing_returns_none(self, tmp_path: Path) -> None:
        """A console script that is not on disk resolves to None."""
        env = PythonEnvironment(interpreter=tmp_path / "python")

        assert env.binary("ruff") is None

    def test_binary_found_with_only_python_executable(self, tmp_path: Path) -> None:
        """Console scripts are found next to a plain --python-executable."""
        interpreter = _make_venv(tmp_path, os.name == "nt")
        suffix = ".exe" if os.name == "nt" else ""
        (interpreter.parent / f"ruff{suffix}").write_text("")

        env = PythonEnvironment.resolve(python_executable=str(interpreter))

        assert env.binary("ruff") == interpreter.parent / f"ruff{suffix}"

    def test_binary_found_in_windows_base_install(self, tmp_path: Path) -> None:
        """A base Windows install's console scripts are found in <prefix>/Scripts."""
        (tmp_path / "python.exe").write_text("")
        scripts = tmp_path / "Scripts"
        scripts.mkdir()
        (scripts / "ruff.exe").write_text("")
        env = PythonEnvironment(interpreter=tmp_path / "python.exe")

        with patch("mcp_tools_py.utils.python_environment._IS_WINDOWS", True):
            assert env.binary("ruff") == scripts / "ruff.exe"

    def test_binary_falls_back_to_interpreter_dir(self, tmp_path: Path) -> None:
        """A script next to python.exe is still found when Scripts lacks it."""
        (tmp_path / "Scripts").mkdir()
        (tmp_path / "ruff.exe").write_text("")
        env = PythonEnvironment(interpreter=tmp_path / "python.exe")

        with patch("mcp_tools_py.utils.python_environment._IS_WINDOWS", True):
            assert env.binary("ruff") == tmp_path / "ruff.exe"
            assert env.binary("black") is None
