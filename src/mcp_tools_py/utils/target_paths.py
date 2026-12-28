"""Check paths a caller names before a tool runs on them."""

import os

from mcp_tools_py.utils.tool_wrapper import ToolFailure


def check_named_paths(
    project_dir: str,
    paths: list[str] | None,
    arg_name: str,
    *,
    folders_only: bool = False,
) -> None:
    """Refuse caller-named paths that cannot be used.

    Relative entries resolve against `project_dir`; absolute paths and paths
    outside the project are allowed.

    Args:
        project_dir: Project directory relative entries resolve against.
        paths: The caller's paths; None means the caller named none.
        arg_name: Argument name used in the error message.
        folders_only: Require every entry to be a folder.

    Raises:
        ToolFailure: empty list, an empty/blank entry, or an entry that does not
            exist (with folders_only: is not a folder).
    """
    if paths is None:
        return
    if not paths:
        raise ToolFailure(
            f"Error: {arg_name} must not be empty; omit it to use the defaults."
        )
    if any(not path.strip() for path in paths):
        raise ToolFailure(f"Error: {arg_name} contains an empty entry.")
    test = os.path.isdir if folders_only else os.path.exists
    missing = [path for path in paths if not test(os.path.join(project_dir, path))]
    if missing and folders_only:
        raise ToolFailure(
            f"Error: {arg_name} not found or not a folder: {', '.join(missing)}; "
            "name a folder path (package names are not accepted)."
        )
    if missing:
        raise ToolFailure(f"Error: {arg_name} not found: {', '.join(missing)}")
