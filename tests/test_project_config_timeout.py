"""Tests for the timeout functions of utils.project_config."""

import os
from pathlib import Path

import pytest

from mcp_tools_py.utils.project_config import (
    DEFAULT_CHECK_TIMEOUT,
    DEFAULT_PYTEST_TIMEOUT,
    ToolName,
    configured_timeout,
    get_check_timeout,
    validate_timeout,
)
from tests.test_project_config import _write_pyproject


class TestValidateTimeout:
    """Tests for the validate_timeout function."""

    def test_returns_positive_int(self) -> None:
        """A positive integer is returned unchanged."""
        assert validate_timeout(45, "timeout_seconds") == 45

    @pytest.mark.parametrize("value", [0, -1])
    def test_rejects_non_positive(self, value: int) -> None:
        """Zero and negative values raise ValueError naming the source."""
        with pytest.raises(ValueError, match="timeout_seconds"):
            validate_timeout(value, "timeout_seconds")

    @pytest.mark.parametrize("value", ["600", True, 1.5, None])
    def test_rejects_non_int(self, value: object) -> None:
        """Non-int values — including bool — raise ValueError."""
        with pytest.raises(ValueError, match="positive integer"):
            validate_timeout(value, "timeout_seconds")


class TestGetCheckTimeout:
    """Tests for the get_check_timeout function."""

    def test_no_pyproject_uses_builtin_default(self, tmp_path: object) -> None:
        """No pyproject.toml and no CLI value falls back to 120."""
        assert get_check_timeout(str(tmp_path), "mypy") == DEFAULT_CHECK_TIMEOUT

    def test_no_pyproject_pytest_uses_pytest_default(self, tmp_path: object) -> None:
        """pytest has its own built-in default of 300."""
        assert get_check_timeout(str(tmp_path), "pytest") == DEFAULT_PYTEST_TIMEOUT

    def test_cli_timeout_beats_builtin(self, tmp_path: object) -> None:
        """A CLI value is used when no config key is present."""
        assert get_check_timeout(str(tmp_path), "mypy", cli_timeout=45) == 45

    def test_cli_timeout_beats_pytest_builtin(self, tmp_path: object) -> None:
        """The CLI value also overrides pytest's higher built-in."""
        assert get_check_timeout(str(tmp_path), "pytest", cli_timeout=45) == 45

    def test_shared_key_beats_cli_timeout(self, tmp_path: object) -> None:
        """check-timeout in pyproject.toml outranks --check-timeout."""
        path = str(tmp_path)
        _write_pyproject(
            path,
            """\
            [tool.mcp-tools-py]
            check-timeout = 200
            """,
        )
        assert get_check_timeout(path, "mypy", cli_timeout=45) == 200

    def test_per_tool_key_beats_shared_key(self, tmp_path: object) -> None:
        """mypy-timeout applies to mypy only; pylint gets check-timeout."""
        path = str(tmp_path)
        _write_pyproject(
            path,
            """\
            [tool.mcp-tools-py]
            check-timeout = 200
            mypy-timeout = 600
            """,
        )
        assert get_check_timeout(path, "mypy") == 600
        assert get_check_timeout(path, "pylint") == 200

    def test_explicit_beats_every_configured_value(self, tmp_path: object) -> None:
        """An explicit per-call value wins over config and CLI."""
        path = str(tmp_path)
        _write_pyproject(
            path,
            """\
            [tool.mcp-tools-py]
            check-timeout = 200
            mypy-timeout = 600
            """,
        )
        assert get_check_timeout(path, "mypy", explicit=90, cli_timeout=45) == 90

    def test_hyphenated_tool_name_resolves(self, tmp_path: object) -> None:
        """lint-imports-timeout is found for tool name 'lint-imports'."""
        path = str(tmp_path)
        _write_pyproject(
            path,
            """\
            [tool.mcp-tools-py]
            lint-imports-timeout = 30
            """,
        )
        assert get_check_timeout(path, "lint-imports") == 30

    def test_deptry_timeout_key_resolves(self, tmp_path: object) -> None:
        """deptry-timeout is found for tool name 'deptry'."""
        path = str(tmp_path)
        _write_pyproject(
            path,
            """\
            [tool.mcp-tools-py]
            deptry-timeout = 75
            """,
        )
        assert get_check_timeout(path, "deptry") == 75

    def test_deptry_uses_builtin_default(self, tmp_path: object) -> None:
        """deptry falls back to the 120-second default when unset."""
        assert get_check_timeout(str(tmp_path), "deptry") == DEFAULT_CHECK_TIMEOUT

    def test_unknown_key_ignored(self, tmp_path: object) -> None:
        """An unrecognised key in the section does not affect resolution."""
        path = str(tmp_path)
        _write_pyproject(
            path,
            """\
            [tool.mcp-tools-py]
            nonsense = 1
            """,
        )
        assert get_check_timeout(path, "mypy") == DEFAULT_CHECK_TIMEOUT

    def test_section_not_a_table_treated_as_absent(self, tmp_path: object) -> None:
        """A non-table [tool] value for the section falls back to defaults."""
        path = str(tmp_path)
        _write_pyproject(
            path,
            """\
            [tool]
            mcp-tools-py = "nope"
            """,
        )
        assert get_check_timeout(path, "mypy") == DEFAULT_CHECK_TIMEOUT

    @pytest.mark.parametrize("value", [0, -1])
    def test_invalid_explicit_raises(self, tmp_path: object, value: int) -> None:
        """An invalid explicit value raises ValueError mentioning it."""
        with pytest.raises(ValueError, match="timeout_seconds"):
            get_check_timeout(str(tmp_path), "mypy", explicit=value)

    def test_invalid_cli_timeout_raises(self, tmp_path: object) -> None:
        """An invalid CLI value raises ValueError naming --check-timeout."""
        with pytest.raises(ValueError, match="--check-timeout"):
            get_check_timeout(str(tmp_path), "mypy", cli_timeout=0)

    @pytest.mark.parametrize("value", ["0", "-5", '"600"', "true"])
    def test_invalid_configured_value_raises(
        self, tmp_path: object, value: str
    ) -> None:
        """An invalid value under a known key raises ValueError naming the key."""
        path = str(tmp_path)
        _write_pyproject(
            path,
            f"""\
            [tool.mcp-tools-py]
            mypy-timeout = {value}
            """,
        )
        with pytest.raises(ValueError, match="mypy-timeout"):
            get_check_timeout(path, "mypy")

    def test_malformed_pyproject_raises(self, tmp_path: object) -> None:
        """Invalid TOML raises ValueError, not TOMLDecodeError."""
        path = str(tmp_path)
        with open(os.path.join(path, "pyproject.toml"), "w", encoding="utf-8") as f:
            f.write("invalid toml {{{{")

        with pytest.raises(ValueError, match="Invalid pyproject.toml"):
            get_check_timeout(path, "mypy")


class TestConfiguredTimeout:
    """Tests for the configured_timeout function."""

    def test_no_pyproject_returns_none(self, tmp_path: Path) -> None:
        """Without pyproject.toml no key sets the timeout."""
        assert configured_timeout(str(tmp_path), "mypy") is None

    def test_no_section_returns_none(self, tmp_path: Path) -> None:
        """A pyproject.toml without [tool.mcp-tools-py] sets nothing."""
        _write_pyproject(
            str(tmp_path),
            """\
            [tool.other]
            x = 1
            """,
        )
        assert configured_timeout(str(tmp_path), "mypy") is None

    def test_tool_key_named_for_its_tool_only(self, tmp_path: Path) -> None:
        """pylint-timeout is named for pylint; mypy has no key."""
        path = str(tmp_path)
        _write_pyproject(
            path,
            """\
            [tool.mcp-tools-py]
            pylint-timeout = 300
            """,
        )
        assert (
            configured_timeout(path, "pylint")
            == "pylint-timeout = 300 in pyproject.toml [tool.mcp-tools-py]"
        )
        assert configured_timeout(path, "mypy") is None

    def test_tool_key_beats_shared_key(self, tmp_path: Path) -> None:
        """With both keys present, the tool's own key is named."""
        path = str(tmp_path)
        _write_pyproject(
            path,
            """\
            [tool.mcp-tools-py]
            check-timeout = 30
            pylint-timeout = 300
            """,
        )
        assert (
            configured_timeout(path, "pylint")
            == "pylint-timeout = 300 in pyproject.toml [tool.mcp-tools-py]"
        )

    @pytest.mark.parametrize("tool", ["mypy", "pytest", "lint-imports"])
    def test_shared_key_applies_to_any_tool(
        self, tmp_path: Path, tool: ToolName
    ) -> None:
        """check-timeout alone is named for every tool."""
        path = str(tmp_path)
        _write_pyproject(
            path,
            """\
            [tool.mcp-tools-py]
            check-timeout = 30
            """,
        )
        assert (
            configured_timeout(path, tool)
            == "check-timeout = 30 in pyproject.toml [tool.mcp-tools-py]"
        )

    def test_invalid_value_raises_naming_key(self, tmp_path: Path) -> None:
        """An invalid value raises ValueError naming the key."""
        path = str(tmp_path)
        _write_pyproject(
            path,
            """\
            [tool.mcp-tools-py]
            pylint-timeout = 0
            """,
        )
        with pytest.raises(ValueError, match="pylint-timeout"):
            configured_timeout(path, "pylint")
