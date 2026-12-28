"""Functions for generating reports and prompts from pylint analysis results."""

import logging
from collections import defaultdict
from typing import NamedTuple

from mcp_tools_py.code_checker_pylint.models import (
    PylintMessage,
    PylintResult,
)
from mcp_tools_py.code_checker_pylint.runners import get_pylint_results
from mcp_tools_py.code_checker_pylint.utils import normalize_path
from mcp_tools_py.log_utils import log_function_call
from mcp_tools_py.utils.project_config import DEFAULT_CHECK_TIMEOUT
from mcp_tools_py.utils.report_budget import (
    Location,
    render_locations,
    render_summary,
)
from mcp_tools_py.utils.report_counts import (
    format_dir_split,
    format_total_line,
    plural,
)
from mcp_tools_py.utils.tool_wrapper import ToolFailure

# Severity priority: lower = more severe
SEVERITY_PRIORITY: dict[str, int] = {
    "fatal": 0,
    "error": 1,
    "warning": 2,
    "refactor": 3,
    "convention": 4,
}


class IssueGroup(NamedTuple):
    """A group of pylint messages sharing the same message_id."""

    message_id: str
    symbol: str
    type: str
    messages: list[PylintMessage]


def _group_and_sort_issues(messages: list[PylintMessage]) -> list[IssueGroup]:
    """Group messages by message_id, sort by severity then frequency (descending).

    Returns:
        Issue groups sorted highest severity / most-frequent first.
    """
    groups: dict[str, list[PylintMessage]] = defaultdict(list)
    for msg in messages:
        groups[msg.message_id].append(msg)

    issue_groups = [
        IssueGroup(
            message_id=mid,
            symbol=msgs[0].symbol,
            type=msgs[0].type,
            messages=msgs,
        )
        for mid, msgs in groups.items()
    ]

    issue_groups.sort(
        key=lambda g: (SEVERITY_PRIORITY.get(g.type, 99), -len(g.messages))
    )
    return issue_groups


def _dir_split(group: IssueGroup, project_dir: str) -> str:
    """Format the group's count split by top-level directory.

    Returns:
        The directory split, e.g. ``(src: 11, tests: 2)``.
    """
    return format_dir_split(
        normalize_path(msg.path, project_dir) for msg in group.messages
    )


def _summary_rows(
    groups: list[IssueGroup], project_dir: str
) -> list[tuple[str, int, str]]:
    """Build the summary rows for `render_summary`.

    Returns:
        One (``<id> <symbol>``, count, directory split) row per group.
    """
    return [
        (
            f"{group.message_id} {group.symbol}",
            len(group.messages),
            _dir_split(group, project_dir),
        )
        for group in groups
    ]


def _location_lines(messages: list[PylintMessage], project_dir: str) -> str:
    """Render the messages as capped location rows.

    Returns:
        ``Locations:`` followed by the rendered rows.
    """
    rows = render_locations(
        [
            Location(normalize_path(m.path, project_dir), m.line, m.message)
            for m in messages
        ]
    )
    return "\n".join(["Locations:", *rows])


logger = logging.getLogger(__name__)


def get_direct_instruction_for_pylint_code(code: str) -> str | None:
    """Provides a direct instruction for a given Pylint code.

    Args:
        code: The Pylint code (e.g., "R0902", "C0411", "W0612").

    Returns:
        A direct instruction string or None if the code is not recognized.
    """
    instructions = {
        "R0902": "Refactor the class by breaking it into smaller classes or using data structures to reduce the number of instance attributes.",  # too-many-instance-attributes
        "C0411": "Organize your imports into three groups: standard library imports, third-party library imports, and local application/project imports, separated by blank lines, with each group sorted alphabetically.",  # wrong-import-order
        "W0612": "Either use the variable or remove the variable assignment if it is not needed.",  # unused-variable
        "W0621": "Avoid shadowing variables from outer scopes.",  # redefined-outer-name
        "W0311": "Ensure consistent indentation using 4 spaces for each level of nesting.",  # bad-indentation
        "W0718": "Explicitly catch only the specific exceptions you expect and handle them appropriately, rather than using a bare `except:` clause.",  # broad-exception-caught
        "E0601": "Ensure a variable is assigned a value before it is used within its scope.",  # used-before-assignment
        "E0602": "Before using a variable, ensure it is either defined within the current scope (e.g., function, class, or global) or imported correctly from a module.",  # undefined-variable
        "E1120": "Provide a value for each parameter in the function call that doesn't have a default value.",  # no-value-for-parameter
        "E0401": "Verify that the module or package you are trying to import is installed and accessible in your Python environment, and that the import statement matches its name and location.",  # import-error
        "E0611": "Verify that the name you are trying to import (e.g., function, class, variable) actually exists within the specified module or submodule and that the spelling is correct.",  # no-name-in-module
        "W4903": "Replace the deprecated argument with its recommended alternative; consult the documentation for the function or method to identify the correct replacement.",  # deprecated-argument
        "W1203": "Use string formatting with the `%` operator or `.format()` method when passing variables to logging functions instead of f-strings; for example, `logging.info('Value: %s', my_variable)` or `logging.info('Value: {}'.format(my_variable))`",  # logging-fstring-interpolation
        "W0613": "Remove the unused argument from the function definition if it is not needed, or if it is needed for compatibility or future use, use `_` as the argument's name to indicate it's intentionally unused, or use it within the function logic.",  # unused-argument
        "C0415": "Move the import statement to the beginning of the file, outside of any conditional blocks, functions, or classes; all imports should be at the top of the file.",  # import-outside-toplevel
        "E0704": "Ensure that a `raise` statement without an exception object or exception type only appears inside an `except` block; it should re-raise the exception that was caught, not be used outside of an exception handling context.",  # misplaced-bare-raise
        "E0001": "Carefully review the indicated line (and potentially nearby lines) for syntax errors such as typos, mismatched parentheses/brackets/quotes, invalid operators, or incorrect use of keywords; consult the Python syntax rules to correct the issue.",  # syntax-error
        "R0911": "Refactor the function to reduce the number of return statements, potentially by simplifying the logic or using helper functions.",  # too-many-return-statements
        "W0707": "When raising a new exception inside an except block, use raise ... from original_exception to preserve the original exception's traceback.",  # raise-missing-from
        "E1125": "Fix the function call by using keyword arguments for parameters that are defined as keyword-only in the function signature. Use the parameter name as a keyword when passing the value.",  # missing-kwoa
        "E1101": "Define the missing attribute or method directly in the class declaration. If the attribute or method should be inherited from a parent class, ensure that the parent class is correctly specified in the class definition.",  # no-member
        "E0213": "Ensure the first parameter of instance methods in a class is named 'self'. This parameter represents the instance of the class and is automatically passed when calling the method on an instance.",  # no-self-argument
        "E1123": "Make sure to only use keyword arguments that are defined in the function or method definition you're calling.",  # unexpected-keyword-argument
    }

    return instructions.get(code)


def get_prompt_for_known_pylint_code(
    code: str, project_dir: str, pylint_results: PylintResult, header: str
) -> str | None:
    """Generate a prompt for a known pylint code with instructions and details.

    Args:
        code: The pylint code (e.g., "E0602")
        project_dir: The project directory path
        pylint_results: The pylint analysis results
        header: First line of the prompt (count, symbol and directory split)

    Returns:
        A formatted prompt string or None if no instruction is found for the code
    """
    instruction = get_direct_instruction_for_pylint_code(code)
    if not instruction:
        return None

    messages = pylint_results.get_messages_filtered_by_message_id(code)
    return f"{header}\n{instruction}\n{_location_lines(messages, project_dir)}"


def get_prompt_for_unknown_pylint_code(
    code: str, project_dir: str, pylint_results: PylintResult, header: str
) -> str:
    """Generate a prompt for an unknown pylint code with issue details.

    Args:
        code: The pylint code (e.g., "E0602")
        project_dir: The project directory path
        pylint_results: The pylint analysis results
        header: First line of the prompt (count, symbol and directory split)

    Returns:
        A formatted prompt string requesting instructions for this code
    """
    messages = pylint_results.get_messages_filtered_by_message_id(code)
    symbol = messages[0].symbol

    return f"""{header}

Please do two things:
1. Please provide 1 direct instruction on how to fix pylint code "{code}" ({symbol}) in the general comment of the response.

2. Please apply that instruction
{_location_lines(messages, project_dir)}"""


@log_function_call
def get_pylint_prompt(
    project_dir: str,
    python_executable: str,
    extra_args: list[str] | None = None,
    target_directories: list[str] | None = None,
    max_issues: int = 1,
    timeout_seconds: int = DEFAULT_CHECK_TIMEOUT,
) -> tuple[str | None, str | None]:
    """Generate a prompt for fixing pylint issues based on the analysis of a project.

    Args:
        project_dir: The path to the project directory to analyze.
        extra_args: Optional list of extra arguments to pass to pylint.
        python_executable: Path to Python interpreter to use for running pylint. Already resolved by server.
        target_directories: Optional list of directories to analyze relative to project_dir.
        max_issues: Number of issue types to show in detail (0 = stats only).
        timeout_seconds: Maximum seconds to wait for pylint.

    Returns:
        A ``(prompt, workers_note)`` pair. ``prompt`` holds the issue details
        and instructions, or None if no issues were found. ``workers_note`` is
        the run's one-line ``workers:`` note, or None when the run has none.

    Raises:
        ToolFailure: pylint could not run (e.g., timeout); the message keeps
            the workers note.
    """
    logger.debug(
        "Starting pylint prompt generation",
        extra={"project_dir": project_dir, "extra_args": extra_args},
    )

    pylint_results = get_pylint_results(
        project_dir,
        python_executable=python_executable,
        extra_args=extra_args,
        target_directories=target_directories,
        timeout_seconds=timeout_seconds,
    )

    # Check if there was an error running pylint (e.g., timeout, execution failure)
    if pylint_results.error is not None:
        logger.error(
            "Pylint execution error detected",
            extra={
                "error": pylint_results.error,
                "return_code": pylint_results.return_code,
            },
        )
        raise ToolFailure(
            "\n\n".join(
                filter(
                    None,
                    [
                        pylint_results.workers_note,
                        f"Pylint analysis failed: {pylint_results.error}",
                    ],
                )
            )
        )

    max_issues = max(0, max_issues)
    groups = _group_and_sort_issues(pylint_results.messages)

    if not groups:
        logger.debug("No pylint issues found", extra={"project_dir": project_dir})
        return None, pylint_results.workers_note

    total_types = len(groups)
    total_occurrences = sum(len(g.messages) for g in groups)
    total_line = format_total_line("pylint", total_occurrences, total_types)

    # Stats-only mode
    if max_issues == 0:
        lines = [
            total_line,
            "",
            *render_summary(_summary_rows(groups, project_dir), top=None),
        ]
        lines.append("\nUse max_issues>=1 to see details for one or more issue types.")
        return "\n".join(lines), pylint_results.workers_note

    logger.debug(
        "Pylint issues found, generating prompt",
        extra={"total_codes": total_types, "max_issues": max_issues},
    )

    # Detailed sections for top N issue types
    sections: list[str] = [total_line]
    for group in groups[:max_issues]:
        header = (
            f"pylint found {plural(len(group.messages), 'issue')} with rule "
            f"{group.message_id} {group.symbol} {_dir_split(group, project_dir)}."
        )
        prompt = get_prompt_for_known_pylint_code(
            group.message_id, project_dir, pylint_results, header
        )
        if prompt is None:
            prompt = get_prompt_for_unknown_pylint_code(
                group.message_id,
                project_dir=project_dir,
                pylint_results=pylint_results,
                header=header,
            )
        sections.append(prompt)

    # Summary for remaining issue types
    remaining = groups[max_issues:]
    if remaining:
        remaining_count = sum(len(g.messages) for g in remaining)
        title = (
            f"--- {plural(len(remaining), 'additional rule')} found "
            f"({remaining_count} occurrences) ---"
        )
        summary = render_summary(_summary_rows(remaining, project_dir), title=title)
        sections.append("\n".join(summary))

    return "\n\n".join(sections), pylint_results.workers_note
