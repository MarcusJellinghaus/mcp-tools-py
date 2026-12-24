"""Shared utility to read target directories from pyproject.toml.

Reads source and test directory paths from pyproject.toml configuration,
with sensible fallbacks when sections are missing.
"""

import dataclasses
import glob
import logging
import os
import shlex
import tomllib
from pathlib import Path, PurePath
from typing import Literal

from mcp_tools_py.utils.pytest_config_file import (
    PytestConfigFile,
    locate_pytest_config,
)

logger = logging.getLogger(__name__)

ToolName = Literal[
    "mypy",
    "pylint",
    "pytest",
    "ruff",
    "bandit",
    "vulture",
    "tach",
    "lint-imports",
    "black",
    "isort",
    "deptry",
]

TargetTool = Literal["formatter", "ruff", "pylint", "mypy", "vulture", "bandit"]

DEFAULT_CHECK_TIMEOUT = 120
DEFAULT_PYTEST_TIMEOUT = 300

_CONFIG_SECTION = "mcp-tools-py"
_SHARED_TIMEOUT_KEY = "check-timeout"
_SCRIPT_DIRS_KEY = "script-directories"
_SCRIPT_TOOLS: frozenset[TargetTool] = frozenset(
    {"formatter", "ruff", "pylint", "mypy"}
)


@dataclasses.dataclass
class TargetDirs:
    """Target directories resolved from pyproject.toml.

    Attributes:
        directories: Combined source + test dirs that exist on disk.
        warnings: Fallback warnings (empty if pyproject.toml had values).
    """

    directories: list[str]
    warnings: list[str]


def get_target_directories(project_dir: str) -> TargetDirs:
    """Read source and test directories from pyproject.toml.

    Parses ``[tool.setuptools.packages.find] where`` for source dirs
    and the pytest config's ``testpaths`` for test dirs.  Falls back
    to ``["src"]`` / ``["tests"]`` respectively when sections are missing.

    Args:
        project_dir: Path to project root containing pyproject.toml.

    Returns:
        A ``TargetDirs`` with the directories that exist on disk and any
        fallback warnings.  A ``ValueError`` propagates when a config file
        is not valid TOML, an ``OSError`` when a config file can't be read.

    Raises:
        ValueError: If none of the resolved directories exist on disk.
    """
    warnings: list[str] = []
    toml_data = _load_pyproject(project_dir)
    src_dirs = _read_source_dirs(toml_data, warnings)
    test_dirs = _read_test_dirs(project_dir, toml_data, warnings)

    # --- filter to existing dirs ---
    combined = src_dirs + test_dirs
    existing = [d for d in combined if os.path.isdir(os.path.join(project_dir, d))]

    if not existing:
        raise ValueError(f"No target directories found: {combined}")

    return TargetDirs(directories=existing, warnings=warnings)


def _read_source_dirs(toml_data: dict[str, object], warnings: list[str]) -> list[str]:
    """Read ``[tool.setuptools.packages.find] where``, defaulting to ``["src"]``.

    Args:
        toml_data: Parsed pyproject.toml data.
        warnings: List to append a fallback warning to.

    Returns:
        The configured source directories, or ``["src"]``.
    """
    src_dirs: list[str] | None = None
    try:
        tool = toml_data["tool"]
        assert isinstance(tool, dict)  # noqa: S101
        setuptools = tool["setuptools"]
        assert isinstance(setuptools, dict)  # noqa: S101
        packages = setuptools["packages"]
        assert isinstance(packages, dict)  # noqa: S101
        find = packages["find"]
        assert isinstance(find, dict)  # noqa: S101
        where = find["where"]
        assert isinstance(where, list)  # noqa: S101
        src_dirs = [str(d) for d in where]
    except (KeyError, AssertionError):
        src_dirs = None

    if src_dirs is None:
        src_dirs = ["src"]
        warnings.append(
            "Warning: [tool.setuptools.packages.find] where not found "
            "in pyproject.toml, defaulting to ['src']"
        )
    return src_dirs


def _read_test_dirs(
    project_dir: str, toml_data: dict[str, object], warnings: list[str]
) -> list[str]:
    """Read the pytest config's ``testpaths``, defaulting to ``["tests"]``.

    Args:
        project_dir: Path to project root.
        toml_data: Parsed pyproject.toml data.
        warnings: List to append a fallback warning to.

    Returns:
        The configured test directories, or ``["tests"]``.  A ``ValueError``
        propagates when ``pytest.toml`` / ``.pytest.toml`` is not valid TOML,
        an ``OSError`` when a config file can't be read.
    """
    config = locate_pytest_config(Path(project_dir), lambda: _tool_tables(toml_data))
    return _test_dirs_from(config, warnings)


def _test_dirs_from(config: PytestConfigFile, warnings: list[str]) -> list[str]:
    """Parse ``testpaths`` of a located pytest config, defaulting to ``["tests"]``.

    INI-style tables accept a string (split like a shell command line) or a
    list; native TOML tables only a list of strings.

    Args:
        config: The located pytest config.
        warnings: List to append a fallback warning to: the config's problem,
            a note naming a set ``testpaths`` value that can't be used and its
            file, or a note naming the file without ``testpaths``.

    Returns:
        The configured test directories, or ``["tests"]``.
    """
    raw = config.table.get("testpaths")
    value = raw
    if config.ini_style and isinstance(value, str):
        try:
            value = shlex.split(value)
        except ValueError:
            value = None
    if config.ini_style and isinstance(value, list):
        return [str(v) for v in value]
    if isinstance(value, list) and all(isinstance(v, str) for v in value):
        return list(value)
    name = config.name or "the pytest config"
    if config.problem:
        warnings.append(config.problem)
    elif raw is not None:
        warnings.append(
            f"Warning: unusable testpaths {raw!r} in {name}, defaulting to ['tests']"
        )
    else:
        warnings.append(
            f"Warning: no usable testpaths in {name}, defaulting to ['tests']"
        )
    return ["tests"]


def get_test_directories(project_dir: str) -> list[str]:
    """Read the test directories from the pytest config, on disk or not.

    Args:
        project_dir: Path to project root containing pyproject.toml.

    Returns:
        The pytest config's ``testpaths``, or ``["tests"]`` when missing.
        A ``ValueError`` propagates when pyproject.toml, ``pytest.toml`` or
        ``.pytest.toml`` is not valid TOML, an ``OSError`` when a config file
        can't be read.
    """
    return _read_test_dirs(project_dir, _load_pyproject(project_dir), [])


def resolve_test_paths(
    project_dir: str, test_folder: str | None
) -> tuple[list[str], str | None]:
    """Choose the test paths to pass to pytest.

    An explicit *test_folder* wins and no config is read.  Otherwise the
    non-empty entries of the pytest config's ``testpaths`` are expanded as
    globs and those that exist are used.  When ``testpaths`` is unset, empty
    or of the wrong type, no entry exists, or the config is not read (an INI
    file wins, or pyproject.toml has both pytest tables), ``tests`` is used.

    Args:
        project_dir: Path to project root containing pyproject.toml.
        test_folder: Explicit test folder, or None to resolve from the config.

    Returns:
        ``(paths, note)``: a non-empty list of paths relative to *project_dir*,
        and a note when ``testpaths`` is set but can't be used or no entry
        exists, or when the pytest config is not read, else None.
        pyproject.toml is parsed only when no dedicated pytest file exists.
        A ``ValueError`` propagates when the config file pytest reads is not
        valid TOML, an ``OSError`` when a config file can't be read.
    """
    if test_folder is not None:
        return [test_folder], None
    root = Path(project_dir)
    config = locate_pytest_config(root, lambda: read_pyproject_tool_tables(root))
    if config.problem:
        return ["tests"], f"{config.problem}. Running 'tests'."
    warnings: list[str] = []
    entries = _test_dirs_from(config, warnings)
    if warnings:
        # A set testpaths that can't be used is reported; an unset one is not.
        unusable = "testpaths" in config.table
        return ["tests"], warnings[0] if unusable else None
    if not entries:
        return ["tests"], None
    paths = [
        path
        for entry in entries
        for path in sorted(glob.iglob(entry, root_dir=project_dir, recursive=True))
    ]
    if paths:
        return paths, None
    return [
        "tests"
    ], f"testpaths entries not found: {entries}; falling back to 'tests'."


def pytest_config_problem(project_dir: str) -> str | None:
    """The problem of the project's pytest config, for explicit-path runs.

    Never raises: a config that can't be read must not turn a run that
    works today into an error.  pytest reports an invalid ``pytest.toml``
    itself, and verify reports both cases.

    Args:
        project_dir: Path to project root.

    Returns:
        A message naming the file when an INI file wins or pyproject.toml
        has both pytest tables; None when the config is fine or a config
        file can't be read or parsed.
    """
    root = Path(project_dir)
    try:
        return locate_pytest_config(
            root, lambda: read_pyproject_tool_tables(root)
        ).problem
    except (ValueError, OSError):
        return None


def resolve_target_directories(
    project_dir: str,
    target_directories: list[str] | None,
    tool: TargetTool,
) -> list[str] | str:
    """Resolve target directories, auto-detecting from pyproject.toml if needed.

    An explicit *target_directories* is returned as given and pyproject.toml
    is not read.  Otherwise the source (``[tool.setuptools.packages.find]
    where``) and test (the pytest config's ``testpaths``) folders that
    exist on disk are used, followed, for the formatter, ruff, pylint and
    mypy, by the ``[tool.mcp-tools-py] script-directories`` folders.  The
    key is validated for every *tool*, so an invalid value is reported even
    by tools that add no scripts.

    For mypy and bandit a folder already covered by another one in the list
    is dropped: the covering folder is kept, of equal folders the first, and
    the order is kept.  A dot-folder below the covering one is kept, since
    mypy skips dot-folders when it walks a folder.  Given both folders, mypy
    stops with "Duplicate module named" and bandit reports the findings
    twice.  The other tools get the full list.

    Args:
        project_dir: Path to project root.
        target_directories: Explicit directories, or None to auto-detect.
        tool: The program the directories are for.

    Returns:
        A list of directory names (source, tests, scripts) on success, or an
        error message string on failure.  Never raises.
    """
    if target_directories is not None:
        return target_directories
    try:
        toml_data = _load_pyproject(project_dir)
        warnings: list[str] = []
        auto = _read_source_dirs(toml_data, warnings) + _read_test_dirs(
            project_dir, toml_data, warnings
        )
        existing = [d for d in auto if os.path.isdir(os.path.join(project_dir, d))]
        scripts = _read_script_dirs(toml_data, project_dir, existing)
    except (ValueError, OSError) as exc:
        return f"Error resolving target directories: {exc}"
    for warning in warnings:
        logger.warning(warning)
    dirs = existing + (scripts if tool in _SCRIPT_TOOLS else [])
    if tool in ("mypy", "bandit"):
        keys = [_path_key(d) for d in dirs]
        dirs = [
            d
            for i, d in enumerate(dirs)
            if not any(
                j != i and _is_inside(keys[i], k, True) and (k != keys[i] or j < i)
                for j, k in enumerate(keys)
            )
        ]
    if dirs:
        return dirs
    return f"Error resolving target directories: No target directories found: {auto}"


def _path_key(entry: str) -> tuple[str, ...]:
    """Lexical comparison key: case- and separator-insensitive where the OS is.

    Returns:
        The path parts of *entry* after ``os.path.normcase``; ``()`` for ``.``.
    """
    return PurePath(os.path.normcase(entry)).parts


def _overlaps(a: tuple[str, ...], b: tuple[str, ...]) -> bool:
    """Compare two path keys from :func:`_path_key`.

    Returns:
        True when either key is a prefix of, or equal to, the other.
    """
    return a[: len(b)] == b or b[: len(a)] == a


def _is_inside(
    inner: tuple[str, ...], outer: tuple[str, ...], skips_dot_folders: bool
) -> bool:
    """Whether walking path key *outer* reaches path key *inner*.

    Args:
        inner: The folder that may be covered.
        outer: The folder that may cover it.
        skips_dot_folders: The tool skips dot-folders when it walks *outer*
            (mypy does, bandit does not), so a folder below *outer* with a
            part starting with ``.`` is not covered.

    Returns:
        True when *outer* is a prefix of, or equal to, *inner*, and, with
        *skips_dot_folders*, no part of *inner* below *outer* starts with ``.``.
    """
    if inner[: len(outer)] != outer:
        return False
    return not skips_dot_folders or not any(
        part.startswith(".") for part in inner[len(outer) :]
    )


def _read_script_dirs(
    toml_data: dict[str, object], project_dir: str, auto_dirs: list[str]
) -> list[str]:
    """Validated, normalised ``[tool.mcp-tools-py] script-directories`` entries.

    Args:
        toml_data: Parsed pyproject.toml data.
        project_dir: Path to project root; entries must be folders inside it.
        auto_dirs: Source and test folders on disk; no entry may overlap one.

    Returns:
        The entries in POSIX form (``./tools/`` gives ``tools``); ``[]`` when
        the key is missing or empty.

    Raises:
        ValueError: on the first invalid entry; the message starts with the key.
    """
    label = f"[tool.{_CONFIG_SECTION}] {_SCRIPT_DIRS_KEY}"
    value = _mcp_tools_section(toml_data).get(_SCRIPT_DIRS_KEY, [])
    if not isinstance(value, list) or not all(isinstance(e, str) for e in value):
        raise ValueError(f"{label}: must be a list of folder names, got {value!r}")

    auto_keys = [(auto, _path_key(auto)) for auto in auto_dirs]
    seen: list[tuple[str, tuple[str, ...]]] = []
    for entry in value:
        path = PurePath(entry)
        if path.drive or path.root or ".." in path.parts or not path.parts:
            raise ValueError(
                f"{label}: entry {entry!r} must be a folder inside the project, "
                "relative to its root"
            )
        if not os.path.isdir(os.path.join(project_dir, entry)):
            raise ValueError(f"{label}: folder {entry!r} not found")
        key = _path_key(entry)
        for earlier, earlier_key in seen:
            if _overlaps(key, earlier_key):
                raise ValueError(f"{label}: folders {earlier!r} and {entry!r} overlap")
        for auto, auto_key in auto_keys:
            if _overlaps(key, auto_key):
                covers = (
                    f"; {auto!r} already covers it"
                    if key[: len(auto_key)] == auto_key
                    else ""
                )
                raise ValueError(
                    f"{label}: folder {entry!r} overlaps source/test folder "
                    f"{auto!r}{covers}"
                )
        seen.append((entry, key))
    return [PurePath(entry).as_posix() for entry in value]


def _resolve_source_dirs(
    project_dir: str,
    explicit: list[str] | None,
    label: str,
    arg_name: str,
    *,
    hint: bool = True,
) -> list[str] | str:
    """Resolve source directories that exist on disk and contain no test path.

    Args:
        project_dir: Path to project root.
        explicit: Explicit directories, or None to auto-detect.
        label: What is being resolved, used in error messages.
        arg_name: Argument name the error tells the caller to pass.
        hint: Whether the error ends with "Pass <arg_name> explicitly." —
            off for callers that have no such argument to pass.

    Returns:
        *explicit* as-is when given; otherwise the source directories from
        pyproject.toml that exist on disk and contain no test path.  An error
        message string when none remain, naming *arg_name* when *hint* is set.
    """
    if explicit is not None:
        return explicit
    warnings: list[str] = []
    try:
        toml_data = _load_pyproject(project_dir)
        src_dirs = _read_source_dirs(toml_data, warnings)
        test_dirs = _read_test_dirs(project_dir, toml_data, warnings)
    except (ValueError, OSError) as exc:
        return f"Error resolving {label}: {exc}"
    for warning in warnings:
        logger.warning(warning)

    root = Path(project_dir)
    test_paths = [(root / t).resolve() for t in test_dirs]
    keep = [
        s
        for s in src_dirs
        if (root / s).is_dir()
        and not any(t.is_relative_to((root / s).resolve()) for t in test_paths)
    ]
    if keep:
        return keep
    message = (
        f"Error resolving {label}: no source directory outside the test "
        f"paths (source: {src_dirs}, tests: {test_dirs})."
    )
    return f"{message} Pass {arg_name} explicitly." if hint else message


def resolve_source_directories(
    project_dir: str, target_directories: list[str] | None, *, hint: bool = True
) -> list[str] | str:
    """Resolve the source directories, excluding test paths.

    Args:
        project_dir: Path to project root.
        target_directories: Explicit directories, or None to auto-detect.
        hint: Whether the error tells the caller to pass
            ``target_directories``.

    Returns:
        *target_directories* as-is when given; otherwise the source directories
        from pyproject.toml that exist on disk and contain no test path.  An
        error message string when none remain, naming ``target_directories``
        when *hint* is set.
    """
    return _resolve_source_dirs(
        project_dir,
        target_directories,
        "source directories",
        "target_directories",
        hint=hint,
    )


def resolve_coverage_source(
    project_dir: str, coverage_source: list[str] | None, *, hint: bool = True
) -> list[str] | str:
    """Resolve the directories to measure coverage for.

    Args:
        project_dir: Path to project root.
        coverage_source: Explicit directories, or None to auto-detect.
        hint: Whether the error tells the caller to pass ``coverage_source``.

    Returns:
        *coverage_source* as-is when given; otherwise the source directories
        from pyproject.toml that exist on disk and contain no test path.  An
        error message string when none remain, naming ``coverage_source``
        when *hint* is set.
    """
    return _resolve_source_dirs(
        project_dir, coverage_source, "coverage source", "coverage_source", hint=hint
    )


def check_line_length_conflicts(
    project_dir: str,
    used_tools: list[str],
) -> list[str]:
    """Check for line-length mismatches across formatter configs in pyproject.toml.

    Compares ``line-length`` settings for black, isort, and ruff.  Tools not
    present in *used_tools* and without an explicit config entry are skipped.

    Args:
        project_dir: Path to project root containing pyproject.toml.
        used_tools: Tool names currently in use (e.g. ``["isort", "black"]``).

    Returns:
        A list of warning strings describing mismatches, or an empty list.
    """
    pyproject_path = os.path.join(project_dir, "pyproject.toml")

    toml_data: dict[str, object] = {}
    if os.path.isfile(pyproject_path):
        with open(pyproject_path, "rb") as f:
            try:
                toml_data = tomllib.load(f)
            except tomllib.TOMLDecodeError:
                return []

    tool_section = toml_data.get("tool")
    if not isinstance(tool_section, dict):
        tool_section = {}

    default_line_length = 88
    lengths: dict[str, int] = {}

    for tool in ("black", "isort", "ruff"):
        tool_cfg = tool_section.get(tool)
        if not isinstance(tool_cfg, dict):
            tool_cfg = {}

        # isort uses underscore: line_length
        key = "line_length" if tool == "isort" else "line-length"
        value = tool_cfg.get(key)

        if value is not None:
            lengths[tool] = int(value)
        elif tool in used_tools:
            lengths[tool] = default_line_length
        # else: skip — tool not configured and not in use

    if len(lengths) <= 1:
        return []

    unique_values = set(lengths.values())
    if len(unique_values) == 1:
        return []

    parts = ", ".join(f"{t}={v}" for t, v in sorted(lengths.items()))
    return [f"Line-length mismatch: {parts}. Formatting may be inconsistent."]


def validate_timeout(value: object, source: str) -> int:
    """Validate that *value* is a positive integer timeout.

    Args:
        value: The candidate timeout value.
        source: Human-readable origin of the value, used in the error message.

    Returns:
        The validated timeout in seconds.

    Raises:
        ValueError: If *value* is not a positive integer.  ``bool`` is
            rejected even though it is an ``int`` subclass.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{source} must be a positive integer, got {value!r}")
    if value <= 0:
        raise ValueError(f"{source} must be a positive integer, got {value}")
    return value


def read_pyproject_tool_tables(project_root: Path) -> dict[str, object]:
    """The ``[tool]`` table of ``project_root/pyproject.toml``, empty when absent.

    Args:
        project_root: Path to project root containing pyproject.toml.

    Returns:
        The ``[tool]`` table as a dict, or an empty dict when the file is
        missing or has no ``[tool]`` table.  A ``ValueError`` from
        :func:`_load_pyproject` propagates when pyproject.toml is not valid
        TOML.
    """
    return _tool_tables(_load_pyproject(str(project_root)))


def _tool_tables(toml_data: dict[str, object]) -> dict[str, object]:
    """The ``[tool]`` table of parsed pyproject.toml data.

    Args:
        toml_data: Parsed pyproject.toml data.

    Returns:
        The table as a dict, or an empty dict when it is missing or not a table.
    """
    tool_section = toml_data.get("tool")
    return tool_section if isinstance(tool_section, dict) else {}


def _mcp_tools_section(toml_data: dict[str, object]) -> dict[str, object]:
    """The ``[tool.mcp-tools-py]`` table of parsed pyproject.toml data.

    Args:
        toml_data: Parsed pyproject.toml data.

    Returns:
        The table as a dict, or an empty dict when it or ``[tool]`` is
        missing or not a table.
    """
    section = _tool_tables(toml_data).get(_CONFIG_SECTION)
    return section if isinstance(section, dict) else {}


def _read_mcp_tools_section(project_dir: str) -> dict[str, object]:
    """Read the ``[tool.mcp-tools-py]`` table from pyproject.toml.

    Args:
        project_dir: Path to project root containing pyproject.toml.

    Returns:
        The section as a dict, or an empty dict when the file or section
        is missing or the section is not a table.  A ``ValueError`` from
        :func:`_load_pyproject` propagates on invalid TOML.
    """
    return _mcp_tools_section(_load_pyproject(project_dir))


def get_check_timeout(
    project_dir: str,
    tool: ToolName,
    explicit: int | None = None,
    cli_timeout: int | None = None,
) -> int:
    """Resolve the subprocess timeout for one run of one program.

    Resolution order: *explicit* argument, ``[tool.mcp-tools-py]
    <tool>-timeout``, ``[tool.mcp-tools-py] check-timeout``, *cli_timeout*,
    then the built-in default (300 for pytest, 120 otherwise).

    Args:
        project_dir: Path to the project being checked.
        tool: Name of the program the timeout applies to.
        explicit: Per-call timeout supplied by the caller, if any.
        cli_timeout: Server-level ``--check-timeout`` value, if any.

    Returns:
        The resolved timeout in seconds.  A ``ValueError`` from
        :func:`_read_mcp_tools_section` or :func:`validate_timeout` propagates
        when pyproject.toml is malformed or a consulted value is not a
        positive integer.
    """
    if explicit is not None:
        return validate_timeout(explicit, "timeout_seconds")

    configured = _configured_key(_read_mcp_tools_section(project_dir), tool)
    if configured is not None:
        return configured[1]

    if cli_timeout is not None:
        return validate_timeout(cli_timeout, "--check-timeout")

    return DEFAULT_PYTEST_TIMEOUT if tool == "pytest" else DEFAULT_CHECK_TIMEOUT


def _configured_key(
    section: dict[str, object], tool: ToolName
) -> tuple[str, int] | None:
    """Find the ``[tool.mcp-tools-py]`` key that sets *tool*'s timeout.

    ``<tool>-timeout`` is consulted before ``check-timeout``.

    Args:
        section: The ``[tool.mcp-tools-py]`` table.
        tool: Name of the program the timeout applies to.

    Returns:
        ``(key, seconds)`` for the first key present, or None.  A
        ``ValueError`` from :func:`validate_timeout` propagates when that
        key's value is not a positive integer.
    """
    for key in (f"{tool}-timeout", _SHARED_TIMEOUT_KEY):
        if key in section:
            seconds = validate_timeout(section[key], f"[tool.{_CONFIG_SECTION}] {key}")
            return key, seconds
    return None


def configured_timeout(project_dir: str, tool: ToolName) -> str | None:
    """Describe the pyproject.toml key that sets *tool*'s timeout.

    Args:
        project_dir: Path to the project being checked.
        tool: Name of the program the timeout applies to.

    Returns:
        E.g. ``"pylint-timeout = 300 in pyproject.toml [tool.mcp-tools-py]"``,
        or None when neither ``<tool>-timeout`` nor ``check-timeout`` is set.
        A ``ValueError`` propagates exactly as from :func:`get_check_timeout`.
    """
    configured = _configured_key(_read_mcp_tools_section(project_dir), tool)
    if configured is None:
        return None
    key, seconds = configured
    return f"{key} = {seconds} in pyproject.toml [tool.{_CONFIG_SECTION}]"


def _load_pyproject(project_dir: str) -> dict[str, object]:
    """Load pyproject.toml from *project_dir*.

    Args:
        project_dir: Path to project root containing pyproject.toml.

    Returns:
        The parsed TOML data, or an empty dict when the file is missing.

    Raises:
        ValueError: If pyproject.toml is not valid TOML.
    """
    pyproject_path = os.path.join(project_dir, "pyproject.toml")
    if not os.path.isfile(pyproject_path):
        return {}

    with open(pyproject_path, "rb") as f:
        try:
            return tomllib.load(f)
        except tomllib.TOMLDecodeError as exc:
            raise ValueError(f"Invalid pyproject.toml: {exc}") from exc
