"""Tests for the rope CLI child process."""

import json
import subprocess
from pathlib import Path


def test_rope_cli_prints_status(project: Path) -> None:
    """The child prints the status next to the result text."""
    import json
    import sys

    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "mcp_tools_py.refactoring.rope_cli",
            "rename_symbol",
            json.dumps(
                {
                    "project_dir": str(project),
                    "file_path": "src/foo.py",
                    "symbol_name": "nope",
                    "new_name": "x",
                    "dry_run": True,
                }
            ),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    output = json.loads(proc.stdout)
    assert output["status"] == "refused"
    assert "Symbol 'nope' not found" in output["result"]


def test_rope_cli_returns_json_error_on_exception() -> None:
    """rope_cli returns structured JSON error, not raw traceback."""
    import subprocess
    import sys

    # Pass valid operation but missing required args to trigger KeyError
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "mcp_tools_py.refactoring.rope_cli",
            "rename_symbol",
            '{"project_dir": "/nonexistent"}',
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 1
    output = json.loads(proc.stdout)
    assert "error" in output


def test_rope_cli_unknown_operation() -> None:
    """rope_cli exits 1 on unknown operation."""
    import subprocess
    import sys

    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "mcp_tools_py.refactoring.rope_cli",
            "unknown_op",
            "{}",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 1
    assert "Unknown operation" in proc.stderr
