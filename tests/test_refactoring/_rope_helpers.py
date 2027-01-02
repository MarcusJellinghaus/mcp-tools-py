"""Stand-ins for the rope child process, shared by the refactoring tests."""

from collections.abc import Callable

from mcp_tools_py.utils.subprocess_runner import CommandResult


def _fake_execute(result: CommandResult) -> Callable[..., CommandResult]:
    """A stand-in for execute_command that returns `result`."""

    def _fake(*_args: object, **_kwargs: object) -> CommandResult:
        return result

    return _fake


def _child(stdout: str, return_code: int = 0) -> CommandResult:
    """A finished child process with `stdout`."""
    return CommandResult(
        return_code=return_code, stdout=stdout, stderr="", timed_out=False
    )
