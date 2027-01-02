"""CLI entry point for rope refactoring operations.

Runs rope operations in an isolated subprocess, so a timeout can kill
them (a thread cannot be killed) and rope's project state stays out of
the MCP server process.

Usage:
    python -m mcp_tools_py.refactoring.rope_cli <operation> <json_args>

Operations: rename_symbol, move_symbol, move_module

Prints `{"status": "done" | "refused" | "failed", "result": <text>}`, or
`{"error": "<Type>: <msg>"}` with exit code 1 on an unexpected exception.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def main() -> None:
    """Parse CLI args and dispatch to the appropriate rope operation."""
    if len(sys.argv) != 3:
        print(f"Usage: {sys.argv[0]} <operation> <json_args>", file=sys.stderr)
        sys.exit(1)

    operation = sys.argv[1]
    valid_ops = {"rename_symbol", "move_symbol", "move_module"}
    if operation not in valid_ops:
        print(f"Unknown operation: {operation}", file=sys.stderr)
        sys.exit(1)

    args = json.loads(sys.argv[2])

    # Import here to keep startup fast and isolated
    from mcp_tools_py.refactoring.move_module import _move_module_impl
    from mcp_tools_py.refactoring.move_symbol import _move_symbol_impl
    from mcp_tools_py.refactoring.rename_symbol import _rename_symbol_impl
    from mcp_tools_py.refactoring.rope_tools import RopeOutcome

    project_dir = Path(args["project_dir"])

    try:
        if operation == "rename_symbol":
            outcome: RopeOutcome = _rename_symbol_impl(
                project_dir,
                args["file_path"],
                args["symbol_name"],
                args["new_name"],
                args["dry_run"],
            )
        elif operation == "move_symbol":
            outcome = _move_symbol_impl(
                project_dir,
                args["source_file"],
                args["symbol_names"],
                args["dest_file"],
                args["dry_run"],
            )
        else:
            outcome = _move_module_impl(
                project_dir,
                args["source_module"],
                args["dest_package"],
                args["dry_run"],
            )
    except Exception as exc:  # noqa: BLE001  # process boundary: every failure is reported as JSON
        print(json.dumps({"error": f"{type(exc).__name__}: {exc}"}))
        sys.exit(1)

    # Output status and text as JSON for structured parsing
    print(json.dumps({"status": outcome.status, "result": outcome.text}))


if __name__ == "__main__":
    main()
