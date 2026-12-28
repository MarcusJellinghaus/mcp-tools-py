"""Tests for shim re-export modules."""

import pathlib


def test_file_utils_read_file_is_reexport() -> None:
    from mcp_coder_utils.fs import read_file as upstream

    from mcp_tools_py.utils.file_utils import read_file

    assert read_file is upstream


def test_pytest_utils_read_file(tmp_path: pathlib.Path) -> None:
    p = tmp_path / "hello.txt"
    p.write_text("hello", encoding="utf-8")
    from mcp_tools_py.code_checker_pytest.utils import read_file

    assert read_file(str(p)) == "hello"


def test_log_utils_reexports() -> None:
    from mcp_coder_utils.log_utils import OUTPUT as u_OUTPUT
    from mcp_coder_utils.log_utils import log_function_call as u_lfc
    from mcp_coder_utils.log_utils import setup_logging as u_sl

    from mcp_tools_py.log_utils import OUTPUT, log_function_call, setup_logging

    assert OUTPUT is u_OUTPUT
    assert log_function_call is u_lfc
    assert setup_logging is u_sl


def test_subprocess_runner_reexports() -> None:
    from mcp_coder_utils.subprocess_runner import CommandResult as u_cr
    from mcp_coder_utils.subprocess_runner import execute_command as u_ec

    from mcp_tools_py.utils.subprocess_runner import CommandResult, execute_command

    assert execute_command is u_ec
    assert CommandResult is u_cr


def test_user_app_data_reexport() -> None:
    from mcp_coder_utils.user_app_data import get_user_app_data_dir as upstream

    from mcp_tools_py.utils.user_app_data import get_user_app_data_dir

    assert get_user_app_data_dir is upstream


def test_text_limit_bound_text_is_reexport() -> None:
    from mcp_coder_utils.text_limit import bound_text as upstream

    from mcp_tools_py.utils.text_limit import bound_text

    assert bound_text is upstream


def test_tool_wrapper_reexports() -> None:
    from mcp_coder_utils.tool_wrapper import ToolFailure as u_tf
    from mcp_coder_utils.tool_wrapper import wrap_tool as u_wt

    from mcp_tools_py.utils.tool_wrapper import ToolFailure, wrap_tool

    assert ToolFailure is u_tf
    assert wrap_tool is u_wt


def test_importlinter_config_has_isolation_contract() -> None:
    """Verify the isolation contract is defined in .importlinter."""
    import pathlib

    config = pathlib.Path(".importlinter").read_text(encoding="utf-8")
    assert "mcp_coder_utils_isolation" in config
