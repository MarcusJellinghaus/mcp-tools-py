"""The Python environment that tools run in and that Python names resolve in."""

import os
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path

# Whether the interpreter layout is the Windows one: `Scripts/python.exe` and
# `<name>.exe` console scripts, rather than `bin/python` and bare `<name>`.
# Read from here rather than from `os.name` directly so that a test can select
# the other layout: patching `os.name` would also change which `pathlib` flavour
# `Path(...)` instantiates, which fails on the platform not being simulated.
_IS_WINDOWS = os.name == "nt"


@dataclass(frozen=True)
class PythonEnvironment:
    """The Python environment that tools run in and that Python names resolve in.

    Attributes:
        interpreter: Path to the Python interpreter of the environment.
        source: Where the interpreter came from: `"--venv-path"`,
            `"--python-executable"` or `"sys.executable"`; None when the
            environment was constructed directly rather than resolved.
        via_path: True when the interpreter was found by a PATH lookup
            because the given name did not exist as a path.

    Equality and hashing use only `interpreter`.
    """

    interpreter: Path
    source: str | None = field(default=None, compare=False)
    via_path: bool = field(default=False, compare=False)

    @classmethod
    def resolve(
        cls,
        python_executable: str | None = None,
        venv_path: str | None = None,
    ) -> "PythonEnvironment":
        """Centralize venv -> python_executable -> sys.executable resolution.

        A name without a directory part is looked up on PATH, so
        `--python-executable python3` resolves to the interpreter a subprocess
        would have started.

        Args:
            python_executable: Path to a Python interpreter, or a bare name to
                look up on PATH.
            venv_path: Deprecated path to a virtual environment. When given, it
                wins over `python_executable`.

        Returns:
            The resolved environment.

        Raises:
            FileNotFoundError: If the resolved interpreter neither exists nor
                is found on PATH.
        """
        if venv_path:
            if _IS_WINDOWS:
                python = Path(venv_path) / "Scripts" / "python.exe"
            else:
                python = Path(venv_path) / "bin" / "python"
            source = "--venv-path"
        elif python_executable:
            python, source = Path(python_executable), "--python-executable"
        else:
            python, source = Path(sys.executable), "sys.executable"

        if not os.path.exists(python):
            on_path = shutil.which(str(python))
            if on_path is None:
                raise FileNotFoundError(
                    f"Python interpreter not found: {python} (from {source})"
                )
            return cls(Path(on_path), source=source, via_path=True)
        return cls(python, source=source)

    @property
    def bin_dir(self) -> Path:
        """Directory holding the environment's console scripts.

        In a venv, and on POSIX, the console scripts sit next to the
        interpreter. A base (non-venv) Windows install, including conda, keeps
        `python.exe` at the prefix root and installs the console scripts into
        `<prefix>/Scripts`; that directory is returned when it exists.

        Returns:
            `<interpreter dir>/Scripts` for a Windows base install, else the
            interpreter's parent directory.
        """
        parent = self.interpreter.parent
        if _IS_WINDOWS and parent.name.lower() != "scripts":
            scripts = parent / "Scripts"
            if os.path.isdir(scripts):
                return scripts
        return parent

    def binary(self, name: str) -> Path | None:
        """Locate a console script of the environment.

        Looks in `bin_dir` first, then next to the interpreter when that is a
        different directory.

        Args:
            name: Console-script filename, without any platform suffix.

        Returns:
            Path to the console script, or None when it is not there.
        """
        filename = f"{name}.exe" if _IS_WINDOWS else name
        directories = [self.bin_dir]
        if self.interpreter.parent != directories[0]:
            directories.append(self.interpreter.parent)
        for directory in directories:
            path = directory / filename
            if os.path.exists(path):
                return path
        return None
