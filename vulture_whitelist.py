# Vulture whitelist for mcp-tools-py
# This file contains identifiers that vulture should not report as dead code

# MCP server entry points and handlers
_.list_resources  # MCP server method
_.get_resource    # MCP server method
_.call_tool       # MCP server method

# FastMCP decorators and handlers
_.run_pytest_check     # FastMCP tool handler
_.run_pylint_check     # FastMCP tool handler  
_.run_mypy_check       # FastMCP tool handler
_.run_lint_imports_check  # FastMCP tool handler
_.run_vulture_check    # FastMCP tool handler
_.run_bandit_check     # FastMCP tool handler
_.run_deptry_check     # FastMCP tool handler
# CLI entry points
_.main  # Entry point function

# Test fixtures and pytest hooks
_.pytest_configure
_.pytest_collection_modifyitems
_.pytest_runtest_setup
pytestmark  # Module-level marks, read by pytest not by name
pytest_collection_finish  # Hook in target_scripts/collect_markers.py, called by pytest

# Configuration and data model fields that may appear unused
_.project_dir
_.test_folder
_.log_level

# Exception classes that may not be directly instantiated
_Error
_Exception

# Model fields that may be accessed dynamically
_.dict
_.json
_.model_dump
_.model_validate

# LogRecord fields used by pytest JSON parsing - appear unused but needed for parsing
_.exc_info
_.exc_text
_.stack_info
_.msecs
_.relativeCreated
_.thread
_.threadName
_.process
_.processName
_.taskName
_.asctime

# Test model fields that may be parsed from JSON
_.teardown
_.when
_.category

# Utility functions that may be used conditionally
_.get_detailed_test_summary  # Used conditionally in reporting

# Test fixtures and mocks that appear unused
_.mock_pytest_results_success  # Test fixture
_.side_effect  # Mock attribute used in tests
_._no_ambient_cache_env  # Autouse fixture, invoked by pytest not by name
_clear_environment_info_cache  # Autouse fixture in tests/conftest.py
_clear_virtual_env  # Autouse fixture in tests/conftest.py
_clear_pytest_env  # Autouse fixture in tests/conftest.py
_isolate_cpu_workers  # Autouse fixture in tests/conftest.py
all_modules_importable  # Fixture requested for its patching, never read by name
_clear_project_cache  # Autouse fixture in tests/test_refactoring/conftest.py and tests/test_environment_integration.py
_fixed_formatter_binary  # Autouse fixture in the formatter runner test modules
_fixed_version_line  # Autouse fixture in the formatter runner test modules
_declare_formatter  # Autouse fixture in tests/test_formatter_tools.py
_no_registered_markers  # Autouse fixture in tests/test_toolkit_verify.py
_inputs  # Fixture named "inputs" in tests/test_code_checker_pytest/test_coverage_merge.py, invoked by pytest
_temp_dir  # Fixture named "temp_dir" in tests/test_code_checker_pytest/test_coverage_merge.py, invoked by pytest
_no_outer_tracing  # Autouse fixture in tests/test_subprocess_tracing.py and tests/test_repo_pytest_config.py
_not_nested  # Autouse fixture in tests/test_code_checker_pytest/test_runner_failures.py
python_executable  # Deprecated runner parameter, accepted and ignored until mcp_coder#1173

# Data file variables used for module resolution
_.module_file_absolute

# MCP tool handler for library introspection
_.get_library_source  # FastMCP tool handler

# MCP tool handler for code formatting
_.run_format_code  # FastMCP tool handler

# Fake tools in tests/test_tool_concurrency.py, registered by decorator and called by name over MCP
slow_tool
fast_tool

# Nested FastMCP test tool in tests/test_is_error/test_wrapper_rows.py, called by name
working
