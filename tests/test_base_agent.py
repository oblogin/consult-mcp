"""Unit tests for BaseCLIAgent (B-01)."""

from __future__ import annotations

import os
import sys

import pytest

from consult_mcp.agents import AgentOutput, BaseCLIAgent, CLIAgentError


def _python_echo_argv(text: str) -> list[str]:
    """Build a cross-platform argv that prints ``text`` to stdout and exits 0."""
    return [sys.executable, "-c", f"import sys; sys.stdout.write({text!r})"]


def _python_stdin_passthrough_argv() -> list[str]:
    """argv that reads stdin and writes it back to stdout."""
    return [sys.executable, "-c", "import sys; sys.stdout.write(sys.stdin.read())"]


def _python_sleep_argv(seconds: float) -> list[str]:
    return [sys.executable, "-c", f"import time; time.sleep({seconds})"]


def _python_fail_argv(code: int, stderr_text: str = "boom") -> list[str]:
    return [
        sys.executable,
        "-c",
        f"import sys; sys.stderr.write({stderr_text!r}); sys.exit({code})",
    ]


async def test_run_returns_stdout_content() -> None:
    """Successful invocation parses stdout into AgentOutput.content."""
    agent = BaseCLIAgent(
        name="test-echo",
        command=_python_stdin_passthrough_argv(),
    )
    out = await agent.run(prompt="hello world")
    assert isinstance(out, AgentOutput)
    assert out.content == "hello world"
    assert out.returncode == 0
    assert out.duration_seconds >= 0
    assert out.sanitized_command  # populated, not empty
    # First element of sanitized_command should be a resolved absolute path
    assert os.path.isabs(out.sanitized_command[0])


async def test_run_raises_when_executable_missing() -> None:
    """Missing executable raises CLIAgentError with 'not found' message."""
    agent = BaseCLIAgent(
        name="ghost",
        command=["this-binary-does-not-exist-zxqwy"],
    )
    with pytest.raises(CLIAgentError) as exc_info:
        await agent.run(prompt="x")
    assert "not found in PATH" in str(exc_info.value)
    assert exc_info.value.returncode is None


async def test_run_times_out() -> None:
    """Timeout triggers CLIAgentError with returncode=None."""
    agent = BaseCLIAgent(
        name="sleeper",
        command=_python_sleep_argv(5.0),
        timeout_seconds=0.5,
    )
    with pytest.raises(CLIAgentError) as exc_info:
        await agent.run(prompt="x")
    assert "timed out" in str(exc_info.value).lower()
    assert exc_info.value.returncode is None


async def test_run_raises_on_nonzero_exit_without_recovery() -> None:
    """Default _recover_from_error returns None → non-zero exit raises CLIAgentError."""
    agent = BaseCLIAgent(
        name="failer",
        command=_python_fail_argv(2, "explosion"),
    )
    with pytest.raises(CLIAgentError) as exc_info:
        await agent.run(prompt="x")
    assert exc_info.value.returncode == 2
    assert "explosion" in exc_info.value.stderr


async def test_recovery_hook_returns_str() -> None:
    """Subclass that returns str from _recover_from_error gets a successful AgentOutput."""

    class GracefulAgent(BaseCLIAgent):
        def _recover_from_error(self, returncode: int, stdout: str, stderr: str) -> str | None:
            return f"recovered:{stderr.strip()}"

    agent = GracefulAgent(
        name="graceful",
        command=_python_fail_argv(1, "soft-failure"),
    )
    out = await agent.run(prompt="x")
    assert out.content == "recovered:soft-failure"
    assert out.returncode == 1


def test_init_rejects_empty_command() -> None:
    """Empty command list is a programmer error and rejected eagerly."""
    with pytest.raises(ValueError):
        BaseCLIAgent(name="x", command=[])


async def test_per_call_timeout_overrides_default() -> None:
    """``timeout=`` argument to run() overrides ``timeout_seconds`` from __init__."""
    agent = BaseCLIAgent(
        name="sleeper",
        command=_python_sleep_argv(5.0),
        timeout_seconds=10.0,  # default would allow it
    )
    with pytest.raises(CLIAgentError):
        await agent.run(prompt="x", timeout=0.5)


async def test_build_command_extension_point() -> None:
    """Subclass _build_command can inject system_prompt-derived args."""

    class WithSystemPrompt(BaseCLIAgent):
        # Subclass consumes system_prompt natively, so base.run() must NOT also
        # prepend it to the user prompt.
        NATIVE_SYSTEM_PROMPT_SUPPORT = True

        def _build_command(self, system_prompt: str | None) -> list[str]:
            cmd = [*self.command, *self.internal_args]
            if system_prompt:
                # Echo the system prompt in front of stdin so the test can detect it.
                cmd[-1] = (
                    "import sys; "
                    f"sys.stdout.write({system_prompt!r} + ':' + sys.stdin.read())"
                )
            return cmd

    agent = WithSystemPrompt(
        name="prefix",
        command=[sys.executable, "-c", "import sys; sys.stdout.write(sys.stdin.read())"],
    )
    out = await agent.run(prompt="payload", system_prompt="SYS")
    assert out.content == "SYS:payload"


async def test_system_prompt_falls_back_to_prepend_when_not_natively_supported() -> None:
    """Subclasses without NATIVE_SYSTEM_PROMPT_SUPPORT see system_prompt prepended."""

    class NoFlag(BaseCLIAgent):
        # Inherits NATIVE_SYSTEM_PROMPT_SUPPORT = False from base.
        pass

    agent = NoFlag(
        name="prepend",
        command=[sys.executable, "-c", "import sys; sys.stdout.write(sys.stdin.read())"],
    )
    out = await agent.run(prompt="user", system_prompt="MYPERSONA")
    # The fallback prepends a "## System instructions" header. Verify the persona
    # text reaches the agent (the exact wrapper text is implementation detail; the
    # invariant is that the persona content is present and ordered before the user).
    assert "MYPERSONA" in out.content
    sys_idx = out.content.find("MYPERSONA")
    user_idx = out.content.find("user")
    assert sys_idx >= 0 and user_idx >= 0 and sys_idx < user_idx
