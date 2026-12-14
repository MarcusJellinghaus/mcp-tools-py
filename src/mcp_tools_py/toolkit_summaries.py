"""One-line error and timeout summaries for PythonToolkit's results."""

from dataclasses import replace

from mcp_coder_utils.toolkit import ActionResult

from mcp_tools_py.utils.project_config import (
    DEFAULT_CHECK_TIMEOUT,
    DEFAULT_PYTEST_TIMEOUT,
    ToolName,
    configured_timeout,
)
from mcp_tools_py.utils.tool_context import ToolContext


def _one_line(text: str) -> str:
    """Collapse `text` onto one line, for use in `ActionResult.summary`.

    Returns:
        `text` with every run of whitespace replaced by a single space.
    """
    return " ".join(text.split())


def _last_line(*outputs: str) -> str:
    """The last non-empty line of the first output that has one.

    Returns:
        That line, stripped, or "" when every output is blank.
    """
    for output in outputs:
        lines = [line.strip() for line in output.splitlines() if line.strip()]
        if lines:
            return lines[-1]
    return ""


def timeout_text(context: ToolContext, tool: ToolName) -> str:
    """Describe the timeout `context` gives `tool` and where it came from.

    The default label is taken from `toolkit_default_timeout`, else the
    built-in default; a pyproject.toml key that set the limit is named
    before it.  `check_timeout` is not consulted: PythonToolkit never sets
    it.

    Returns:
        E.g. "timed out after 300 s (pylint-timeout = 300 in pyproject.toml
        [tool.mcp-tools-py]; check default 600 s)".  A ``ValueError``
        propagates when pyproject.toml is malformed.
    """
    seconds = context.resolve_timeout(tool)
    kind = "test" if tool == "pytest" else "check"
    if context.toolkit_default_timeout is not None:
        default = f"{kind} default {context.toolkit_default_timeout} s"
    elif tool == "pytest":
        default = f"pytest default {DEFAULT_PYTEST_TIMEOUT} s"
    else:
        default = f"default {DEFAULT_CHECK_TIMEOUT} s"
    setting = configured_timeout(str(context.project_dir), tool)
    source = f"{setting}; {default}" if setting else default
    return f"timed out after {seconds} s ({source})"


def _named(label: str, text: str) -> str:
    """Put `text` on one line, led by `label` unless it already names it.

    Returns:
        `text` collapsed by `_one_line`, prefixed with `"<label>: "` unless
        it already starts with `label` (case-insensitive).
    """
    line = _one_line(text)
    return line if line.lower().startswith(label.lower()) else f"{label}: {line}"


def _timed_out(
    context: ToolContext, tool: ToolName, details: str | None
) -> ActionResult:
    """Report that `tool` timed out, naming the limit and where it came from.

    Returns:
        status="error" with summary `"<tool> timed out after N s (<source>)"`
        and the runner's own `details` (possibly multi-line) in `raw`.
    """
    return ActionResult(
        status="error",
        summary=f"{tool} {timeout_text(context, tool)}",
        raw=details or "",
    )


def _name_error(tool: str, result: ActionResult) -> ActionResult:
    """Give an error result a one-line summary that names `tool`.

    A multi-line summary is kept in `raw` when `raw` is empty, so no detail
    is lost.

    Returns:
        `result` unchanged unless its status is "error"; otherwise a copy
        whose summary is `_named(tool, summary)`.
    """
    if result.status != "error":
        return result
    text = result.summary.strip()
    raw = result.raw or (text if "\n" in text else "")
    return replace(result, summary=_named(tool, text), raw=raw)
