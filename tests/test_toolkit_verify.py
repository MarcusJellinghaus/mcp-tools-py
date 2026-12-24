"""Tests for PythonToolkit.verify()."""

from collections.abc import Callable, Iterator
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from mcp_coder_utils.toolkit import ActionResult, VerifyItem

from mcp_tools_py.toolkit import (
    UNATTENDED_EXCLUDED_MARKERS,
    PythonToolkit,
    _registered_markers,
)
from mcp_tools_py.toolkit_pytest import PYTEST_CONFIG_ITEM, diagnose_group
from mcp_tools_py.utils.cpu_workers import VALID_VALUES_HINT
from mcp_tools_py.utils.environment_info import EnvironmentInfo
from mcp_tools_py.utils.tool_context import ToolContext
from tests.conftest import make_command_result, make_environment_info

_RUFF_PYPROJECT = '[tool.ruff.format]\nquote-style = "double"\n'
_GET_ENVIRONMENT_INFO = "mcp_tools_py.utils.tool_context.get_environment_info"
_REGISTERED_MARKERS = "mcp_tools_py.toolkit._registered_markers"
_COLLECT_MARKS = "mcp_tools_py.toolkit.collect_marks"
_BOTH = make_environment_info(
    distributions={"pytest-json-report": "1.5.0", "pytest-cov": "7.1.0"}
)


@pytest.fixture(autouse=True)
def _no_registered_markers() -> Iterator[MagicMock]:
    """Keep verify("test") from running `pytest --markers` in a subprocess."""
    with patch(_REGISTERED_MARKERS, return_value=[]) as mock:
        yield mock


class TestVerify:
    """verify() checks every tool PythonToolkit drives, plus the formatter."""

    def test_healthy_environment_is_all_ok(self, tmp_path: Path) -> None:
        (tmp_path / "pyproject.toml").write_text(_RUFF_PYPROJECT)
        (tmp_path / "src").mkdir()
        (tmp_path / "tests").mkdir()

        with patch(_GET_ENVIRONMENT_INFO, return_value=_BOTH):
            items = PythonToolkit().verify(tmp_path)

        assert len(items) == 17
        assert all(item.status == "ok" for item in items)
        names = {item.name for item in items}
        assert names == {
            "target directories",
            "pytest_workers",
            "pylint_workers",
            "mypy",
            "pylint",
            "pytest",
            "deptry",
            "black",
            "isort",
            "ruff",
            "bandit",
            "vulture",
            "tach",
            "lint-imports",
            "pytest-json-report",
            "pytest-cov",
            "formatter",
        }

    def test_missing_console_script_tool_is_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        (tmp_path / "pyproject.toml").write_text(_RUFF_PYPROJECT)
        monkeypatch.setattr(
            ToolContext,
            "is_tool_available",
            lambda self, tool_name: tool_name != "bandit",
        )

        items = PythonToolkit().verify(tmp_path)

        by_name = {item.name: item for item in items}
        assert by_name["bandit"].status == "error"
        assert by_name["bandit"].message
        assert by_name["mypy"].status == "ok"
        assert by_name["formatter"].status == "ok"

    def test_no_formatter_declared_is_error(self, tmp_path: Path) -> None:
        (tmp_path / "pyproject.toml").write_text('[project]\nname = "demo"\n')

        items = PythonToolkit().verify(tmp_path)

        by_name = {item.name: item for item in items}
        assert by_name["formatter"].status == "error"
        assert by_name["formatter"].message

    def test_stale_virtual_env_is_single_environment_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("VIRTUAL_ENV", str(tmp_path / "missing"))

        items = PythonToolkit().verify(tmp_path)

        assert len(items) == 1
        assert items[0].name == "environment"
        assert items[0].status == "error"
        assert "VIRTUAL_ENV" in items[0].message


class TestVerifyAction:
    """verify(action=...) checks only the tools that action drives."""

    def test_format_on_ruff_project_reports_formatter_and_ruff(
        self, tmp_path: Path
    ) -> None:
        (tmp_path / "pyproject.toml").write_text(_RUFF_PYPROJECT)

        items = PythonToolkit().verify(tmp_path, "format")

        assert {item.name for item in items} == {"formatter", "ruff"}
        assert all(item.status == "ok" for item in items)

    def test_format_on_black_project_reports_black_and_isort(
        self, tmp_path: Path
    ) -> None:
        (tmp_path / "pyproject.toml").write_text("[tool.black]\nline-length = 88\n")

        items = PythonToolkit().verify(tmp_path, "format")

        assert {item.name for item in items} == {"formatter", "black", "isort"}

    def test_format_without_formatter_is_formatter_error_only(
        self, tmp_path: Path
    ) -> None:
        (tmp_path / "pyproject.toml").write_text('[project]\nname = "demo"\n')

        items = PythonToolkit().verify(tmp_path, "format")

        assert len(items) == 1
        assert items[0].name == "formatter"
        assert items[0].status == "error"
        assert items[0].message

    def test_check_reports_every_full_tool(self, tmp_path: Path) -> None:
        (tmp_path / "pyproject.toml").write_text(_RUFF_PYPROJECT)

        items = PythonToolkit().verify(tmp_path, "check")

        assert {item.name for item in items} == {
            "mypy",
            "pylint",
            "vulture",
            "lint-imports",
            "tach",
            "ruff",
            "bandit",
            "deptry",
            "pylint_workers",
            "target directories",
        }

    def test_test_reports_pytest(self, tmp_path: Path) -> None:
        (tmp_path / "pyproject.toml").write_text(_RUFF_PYPROJECT)

        with patch(_GET_ENVIRONMENT_INFO, return_value=_BOTH):
            items = PythonToolkit().verify(tmp_path, "test")

        assert {item.name for item in items} == {
            "pytest",
            "pytest-json-report",
            "pytest-cov",
            "pytest_workers",
        }

    @pytest.mark.parametrize("action", ["format", "check"])
    def test_non_test_actions_omit_pytest_workers(
        self, tmp_path: Path, action: str
    ) -> None:
        (tmp_path / "pyproject.toml").write_text(_RUFF_PYPROJECT)

        items = PythonToolkit().verify(tmp_path, action)

        assert "pytest_workers" not in {item.name for item in items}

    @pytest.mark.parametrize("action", ["format", "test"])
    def test_non_check_actions_omit_pylint_workers(
        self, tmp_path: Path, action: str
    ) -> None:
        (tmp_path / "pyproject.toml").write_text(_RUFF_PYPROJECT)

        with patch(_GET_ENVIRONMENT_INFO, return_value=_BOTH):
            items = PythonToolkit().verify(tmp_path, action)

        assert "pylint_workers" not in {item.name for item in items}

    @pytest.mark.parametrize("action", ["format", "test"])
    def test_format_and_test_omit_target_directories(
        self, tmp_path: Path, action: str
    ) -> None:
        (tmp_path / "pyproject.toml").write_text(_RUFF_PYPROJECT)

        with patch(_GET_ENVIRONMENT_INFO, return_value=_BOTH):
            items = PythonToolkit().verify(tmp_path, action)

        assert "target directories" not in {item.name for item in items}

    @pytest.mark.parametrize("action", [None, "test"])
    def test_missing_plugins_are_error_and_warning(
        self, tmp_path: Path, action: str | None
    ) -> None:
        (tmp_path / "pyproject.toml").write_text(_RUFF_PYPROJECT)

        with patch(
            _GET_ENVIRONMENT_INFO,
            return_value=make_environment_info(distributions={}),
        ):
            items = PythonToolkit().verify(tmp_path, action)

        by_name = {item.name: item for item in items}
        assert by_name["pytest-json-report"].status == "error"
        assert (
            "pytest-json-report is not available"
            in by_name["pytest-json-report"].message
        )
        assert by_name["pytest-cov"].status == "warning"
        assert "full" in by_name["pytest-cov"].message

    @pytest.mark.parametrize("action", [None, "test"])
    def test_broken_probe_fails_open(self, tmp_path: Path, action: str | None) -> None:
        (tmp_path / "pyproject.toml").write_text(_RUFF_PYPROJECT)
        broken = EnvironmentInfo(
            version="", sys_path=(), distributions={}, importable={}, error="boom"
        )

        with patch(_GET_ENVIRONMENT_INFO, return_value=broken):
            items = PythonToolkit().verify(tmp_path, action)

        by_name = {item.name: item for item in items}
        assert by_name["pytest-json-report"].status == "ok"
        assert by_name["pytest-cov"].status == "ok"

    def test_undeclared_action_is_error(self, tmp_path: Path) -> None:
        items = PythonToolkit().verify(tmp_path, "deploy")

        assert len(items) == 1
        assert items[0].name == "deploy"
        assert items[0].status == "error"
        assert items[0].message


class TestVerifyPytestWorkers:
    """verify() reports the pytest_workers setting for actions None and "test"."""

    @staticmethod
    def _item(tmp_path: Path, action: str | None) -> VerifyItem:
        (tmp_path / "pyproject.toml").write_text(_RUFF_PYPROJECT)
        with patch(_GET_ENVIRONMENT_INFO, return_value=_BOTH):
            items = PythonToolkit().verify(tmp_path, action)
        by_name = {item.name: item for item in items}
        return by_name["pytest_workers"]

    @pytest.mark.parametrize("action", [None, "test"])
    def test_no_config_is_auto_default(
        self, tmp_path: Path, action: str | None
    ) -> None:
        item = self._item(tmp_path, action)

        assert item.status == "ok"
        assert item.message == "auto (default)"
        assert item.hint is None

    @pytest.mark.parametrize("action", [None, "test"])
    def test_integer_from_config(
        self,
        tmp_path: Path,
        action: str | None,
        user_config: Callable[[str], Path],
    ) -> None:
        user_config("[mcp_tools_py]\npytest_workers = 4\n")

        item = self._item(tmp_path, action)

        assert item.status == "ok"
        assert item.message == "4 (config.toml)"

    @pytest.mark.parametrize("action", [None, "test"])
    def test_invalid_value_is_warning_with_valid_values(
        self,
        tmp_path: Path,
        action: str | None,
        user_config: Callable[[str], Path],
    ) -> None:
        user_config('[mcp_tools_py]\npytest_workers = "x"\n')

        item = self._item(tmp_path, action)

        assert item.status == "warning"
        assert item.hint is not None
        assert '"auto"' in item.hint
        assert '"all"' in item.hint
        assert "integer" in item.hint

    @pytest.mark.parametrize("action", [None, "test"])
    def test_invalid_toml_is_warning(
        self,
        tmp_path: Path,
        action: str | None,
        user_config: Callable[[str], Path],
    ) -> None:
        user_config("[mcp_tools_py\npytest_workers = 4\n")

        item = self._item(tmp_path, action)

        assert item.status == "warning"
        assert "invalid TOML" in item.message


class TestVerifyPylintWorkers:
    """verify() reports the pylint_workers setting for actions None and "check"."""

    @staticmethod
    def _item(tmp_path: Path, action: str | None) -> VerifyItem:
        (tmp_path / "pyproject.toml").write_text(_RUFF_PYPROJECT)
        with patch(_GET_ENVIRONMENT_INFO, return_value=_BOTH):
            items = PythonToolkit().verify(tmp_path, action)
        by_name = {item.name: item for item in items}
        return by_name["pylint_workers"]

    @pytest.mark.parametrize("action", [None, "check"])
    def test_no_config_is_auto_default(
        self, tmp_path: Path, action: str | None
    ) -> None:
        item = self._item(tmp_path, action)

        assert (item.status, item.message, item.hint) == (
            "ok",
            "auto (default)",
            None,
        )

    @pytest.mark.parametrize("action", [None, "check"])
    def test_integer_from_config(
        self,
        tmp_path: Path,
        action: str | None,
        user_config: Callable[[str], Path],
    ) -> None:
        user_config("[mcp_tools_py]\npylint_workers = 2\n")

        item = self._item(tmp_path, action)

        assert item.status == "ok"
        assert item.message == "2 (config.toml)"

    @pytest.mark.parametrize("action", [None, "check"])
    def test_invalid_value_is_warning_with_valid_values(
        self,
        tmp_path: Path,
        action: str | None,
        user_config: Callable[[str], Path],
    ) -> None:
        user_config('[mcp_tools_py]\npylint_workers = "x"\n')

        item = self._item(tmp_path, action)

        assert item.status == "warning"
        assert item.hint == VALID_VALUES_HINT


class TestVerifyMarkerGroups:
    """verify("test") reports empty `test@unattended` integration groups."""

    @staticmethod
    def _verify(
        tmp_path: Path,
        registered: list[str] | ActionResult,
        marks: dict[str, list[str]] | str,
        action: str | None = "test",
        config: dict[str, object] | None = None,
    ) -> tuple[list[VerifyItem], MagicMock, MagicMock]:
        (tmp_path / "pyproject.toml").write_text(_RUFF_PYPROJECT)
        with (
            patch(_GET_ENVIRONMENT_INFO, return_value=_BOTH),
            patch(_REGISTERED_MARKERS, return_value=registered) as read,
            patch(_COLLECT_MARKS, return_value=marks) as collect,
        ):
            items = PythonToolkit(config or {}).verify(tmp_path, action)
        return items, read, collect

    def test_group_of_excluded_carriers_is_warning(self, tmp_path: Path) -> None:
        marks = {
            "tests/test_a.py::test_one": ["integration", "claude_cli_integration"],
            "tests/test_a.py::test_two": ["integration", "claude_cli_integration"],
        }

        items, _, _ = self._verify(tmp_path, ["integration"], marks)

        marker_items = [i for i in items if i.name.startswith("marker")]
        assert len(marker_items) == 1
        assert marker_items[0].name == "marker:integration"
        assert marker_items[0].status == "warning"
        assert marker_items[0].message == diagnose_group(
            "integration", [], UNATTENDED_EXCLUDED_MARKERS, marks
        )

    def test_group_with_a_selected_test_has_no_item(self, tmp_path: Path) -> None:
        marks = {"tests/test_a.py::test_one": ["integration"]}

        items, _, _ = self._verify(tmp_path, ["integration"], marks)

        assert not [i for i in items if i.name.startswith("marker")]

    def test_no_integration_marker_skips_collection(self, tmp_path: Path) -> None:
        items, _, collect = self._verify(
            tmp_path, ["slow", "claude_cli_integration"], {}
        )

        collect.assert_not_called()
        assert not [i for i in items if i.name.startswith("marker")]

    def test_failed_collection_is_marker_groups_warning(self, tmp_path: Path) -> None:
        items, _, _ = self._verify(tmp_path, ["integration"], "collection broke")

        marker_items = [i for i in items if i.name.startswith("marker")]
        assert len(marker_items) == 1
        assert marker_items[0].name == "marker groups"
        assert marker_items[0].status == "warning"
        assert marker_items[0].message == "collection broke"

    def test_failed_marker_read_is_marker_groups_warning(self, tmp_path: Path) -> None:
        failed = ActionResult(
            status="error", summary="pytest: markers unreadable", raw="unreadable"
        )

        items, _, collect = self._verify(tmp_path, failed, {})

        collect.assert_not_called()
        marker_items = [i for i in items if i.name.startswith("marker")]
        assert len(marker_items) == 1
        assert marker_items[0].name == "marker groups"
        assert marker_items[0].status == "warning"
        assert marker_items[0].message == "unreadable"

    def test_timed_out_marker_read_keeps_message(self, tmp_path: Path) -> None:
        (tmp_path / "pyproject.toml").write_text(_RUFF_PYPROJECT)
        with (
            patch(_GET_ENVIRONMENT_INFO, return_value=_BOTH),
            patch(_REGISTERED_MARKERS, new=_registered_markers),
            patch(
                "mcp_tools_py.toolkit.execute_command",
                return_value=make_command_result(return_code=-1, timed_out=True),
            ),
            patch(_COLLECT_MARKS) as collect,
        ):
            items = PythonToolkit().verify(tmp_path, "test")

        collect.assert_not_called()
        marker_items = [i for i in items if i.name.startswith("marker")]
        assert [(i.name, i.status, i.message) for i in marker_items] == [
            (
                "marker groups",
                "warning",
                "Could not read the project's pytest markers: "
                "timed out after 300 seconds.",
            )
        ]

    def test_unreadable_config_is_marker_groups_warning(self, tmp_path: Path) -> None:
        """An OSError locating the test paths becomes a warning, not a crash."""
        (tmp_path / "pyproject.toml").write_text(_RUFF_PYPROJECT)
        with (
            patch(_GET_ENVIRONMENT_INFO, return_value=_BOTH),
            patch(_REGISTERED_MARKERS, return_value=["integration"]),
            patch(
                "mcp_tools_py.toolkit_pytest.resolve_test_paths",
                side_effect=OSError("tox.ini unreadable"),
            ),
        ):
            items = PythonToolkit().verify(tmp_path, "test")

        marker_items = [i for i in items if i.name.startswith("marker")]
        assert len(marker_items) == 1
        assert marker_items[0].name == "marker groups"
        assert marker_items[0].status == "warning"
        assert "tox.ini unreadable" in marker_items[0].message

    def test_no_action_reads_no_markers(self, tmp_path: Path) -> None:
        items, read, collect = self._verify(tmp_path, ["integration"], {}, None)

        read.assert_not_called()
        collect.assert_not_called()
        assert not [i for i in items if i.name.startswith("marker")]


class TestVerifyExternalMarkers:
    """verify() reports an invalid `external-markers` value and unregistered names."""

    @pytest.mark.parametrize("action", [None, "test"])
    def test_invalid_value_is_single_error_item(
        self, tmp_path: Path, action: str | None
    ) -> None:
        items, _, collect = TestVerifyMarkerGroups._verify(
            tmp_path,
            ["integration"],
            {},
            action,
            config={"external-markers": "mssql_integration"},
        )

        config_items = [i for i in items if i.name == "external-markers"]
        assert len(config_items) == 1
        assert config_items[0].status == "error"
        assert "external-markers" in config_items[0].message
        collect.assert_not_called()
        assert not [i for i in items if i.name.startswith("marker")]

    def test_format_ignores_invalid_value(self, tmp_path: Path) -> None:
        items, _, _ = TestVerifyMarkerGroups._verify(
            tmp_path, ["integration"], {}, "format", config={"external-markers": 1}
        )

        assert "external-markers" not in {i.name for i in items}

    def test_unregistered_name_is_warning(self, tmp_path: Path) -> None:
        items, _, _ = TestVerifyMarkerGroups._verify(
            tmp_path,
            ["integration"],
            {},
            config={"external-markers": ["mssql_integration", "integration"]},
        )

        config_items = [i for i in items if i.name == "external-markers"]
        assert len(config_items) == 1
        assert config_items[0].status == "warning"
        assert config_items[0].message == (
            "not registered pytest markers: mssql_integration - check for a typo"
        )

    def test_registered_names_have_no_item(self, tmp_path: Path) -> None:
        items, _, _ = TestVerifyMarkerGroups._verify(
            tmp_path,
            ["integration", "mssql_integration"],
            {},
            config={"external-markers": ["mssql_integration", "integration"]},
        )

        assert "external-markers" not in {i.name for i in items}

    def test_default_list_is_not_checked(self, tmp_path: Path) -> None:
        items, _, _ = TestVerifyMarkerGroups._verify(tmp_path, ["integration"], {})

        assert "external-markers" not in {i.name for i in items}

    def test_override_drives_group_diagnosis(self, tmp_path: Path) -> None:
        marks = {
            "tests/test_a.py::test_one": ["integration", "slow"],
            "tests/test_a.py::test_two": ["integration", "slow"],
        }

        items, _, _ = TestVerifyMarkerGroups._verify(
            tmp_path,
            ["integration", "slow"],
            marks,
            config={"external-markers": ["slow"]},
        )

        by_name = {i.name: i for i in items}
        assert "external-markers" not in by_name
        assert by_name["marker:integration"].status == "warning"
        assert by_name["marker:integration"].message == diagnose_group(
            "integration", [], ["not slow"], marks
        )


class TestVerifyPytestConfig:
    """verify() reports a pytest config mcp-tools-py can't read (None and "test")."""

    @staticmethod
    def _config_items(tmp_path: Path, action: str | None) -> list[VerifyItem]:
        with patch(_GET_ENVIRONMENT_INFO, return_value=_BOTH):
            items = PythonToolkit().verify(tmp_path, action)
        return [i for i in items if i.name == PYTEST_CONFIG_ITEM]

    @pytest.mark.parametrize("action", [None, "test"])
    def test_pytest_ini_is_error(self, tmp_path: Path, action: str | None) -> None:
        (tmp_path / "pyproject.toml").write_text(_RUFF_PYPROJECT)
        (tmp_path / "pytest.ini").write_text("[pytest]\naddopts = -q\n")

        config_items = self._config_items(tmp_path, action)

        assert len(config_items) == 1
        assert config_items[0].status == "error"
        message = config_items[0].message
        assert "pytest.ini" in message
        assert "pyproject.toml" in message
        assert "pytest.toml" in message

    @pytest.mark.parametrize("action", ["format", "check"])
    def test_non_test_actions_have_no_item(self, tmp_path: Path, action: str) -> None:
        (tmp_path / "pyproject.toml").write_text(_RUFF_PYPROJECT)
        (tmp_path / "pytest.ini").write_text("[pytest]\naddopts = -q\n")

        assert not self._config_items(tmp_path, action)

    def test_setup_cfg_is_error(self, tmp_path: Path) -> None:
        (tmp_path / "pyproject.toml").write_text(_RUFF_PYPROJECT)
        (tmp_path / "setup.cfg").write_text("[tool:pytest]\naddopts = -q\n")

        config_items = self._config_items(tmp_path, "test")

        assert len(config_items) == 1
        assert config_items[0].status == "error"
        assert "setup.cfg" in config_items[0].message

    def test_both_pyproject_tables_is_error(self, tmp_path: Path) -> None:
        (tmp_path / "pyproject.toml").write_text(
            _RUFF_PYPROJECT
            + '[tool.pytest]\naddopts = ["-q"]\n'
            + '[tool.pytest.ini_options]\naddopts = "-q"\n'
        )

        config_items = self._config_items(tmp_path, "test")

        assert len(config_items) == 1
        assert config_items[0].status == "error"

    def test_invalid_pytest_toml_is_error(self, tmp_path: Path) -> None:
        (tmp_path / "pyproject.toml").write_text(_RUFF_PYPROJECT)
        (tmp_path / "pytest.toml").write_text("[pytest\naddopts = 1\n")

        config_items = self._config_items(tmp_path, "test")

        assert len(config_items) == 1
        assert config_items[0].status == "error"
        assert "pytest.toml" in config_items[0].message

    def test_pytest_toml_has_no_item(self, tmp_path: Path) -> None:
        (tmp_path / "pyproject.toml").write_text(_RUFF_PYPROJECT)
        (tmp_path / "pytest.toml").write_text('[pytest]\naddopts = ["-q"]\n')

        assert not self._config_items(tmp_path, "test")

    def test_valid_pytest_toml_next_to_invalid_pyproject_has_no_item(
        self, tmp_path: Path
    ) -> None:
        (tmp_path / "pyproject.toml").write_text("[tool.ruff\n")
        (tmp_path / "pytest.toml").write_text('[pytest]\naddopts = ["-q"]\n')

        assert not self._config_items(tmp_path, "test")
