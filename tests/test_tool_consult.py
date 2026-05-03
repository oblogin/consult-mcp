"""Unit tests for the ``consult`` MCP tool (D-02).

Mocks ``_AGENTS`` and ``_PERSONAS`` on the server module so tests don't depend on
real CLIs. Calls the ``consult`` coroutine directly (bypassing FastMCP transport layer).
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from consult_mcp import server
from consult_mcp.agents.base import AgentOutput, CLIAgentError
from consult_mcp.tools.consult import consult


@pytest.fixture
def mock_registries(monkeypatch: pytest.MonkeyPatch) -> dict:
    """Replace _AGENTS and _PERSONAS with mocks. Returns dict for fine-grained tweaks."""
    fake_persona = MagicMock()
    fake_persona.name = "default"
    fake_persona.system_prompt = "You are helpful."

    fake_personas = MagicMock()
    fake_personas.get = MagicMock(return_value=fake_persona)
    fake_personas.names = MagicMock(return_value=["default", "architect"])

    fake_agent = MagicMock()
    fake_agent.run = AsyncMock(
        return_value=AgentOutput(
            content="42",
            returncode=0,
            stdout="42",
            stderr="",
            duration_seconds=0.123,
            sanitized_command=["/usr/bin/fake"],
        )
    )

    fake_agents = MagicMock()
    fake_agents.get = MagicMock(return_value=fake_agent)
    fake_agents.names = MagicMock(return_value=["claude", "codex", "gemini"])

    monkeypatch.setattr(server, "_AGENTS", fake_agents)
    monkeypatch.setattr(server, "_PERSONAS", fake_personas)

    return {
        "agents": fake_agents,
        "personas": fake_personas,
        "agent": fake_agent,
        "persona": fake_persona,
    }


async def test_consult_success(mock_registries: dict) -> None:
    """Successful call returns status=success with content + metadata."""
    result = await consult(agent="claude", prompt="What is 6 * 7?")
    assert result["status"] == "success"
    assert result["agent"] == "claude"
    assert result["persona"] == "default"
    assert result["response"] == "42"
    assert result["metadata"]["duration_seconds"] == 0.123
    assert result["metadata"]["returncode"] == 0
    # Verify agent.run was awaited with expected args.
    mock_registries["agent"].run.assert_awaited_once()
    kwargs = mock_registries["agent"].run.await_args.kwargs
    assert kwargs["prompt"] == "What is 6 * 7?"
    assert kwargs["system_prompt"] == "You are helpful."


async def test_consult_unknown_agent(mock_registries: dict) -> None:
    """Unknown agent → status=error, type=unknown_agent, lists available."""
    result = await consult(agent="ghost", prompt="x")
    assert result["status"] == "error"
    assert result["error"]["type"] == "unknown_agent"
    assert "ghost" in result["error"]["message"]
    assert "claude" in result["error"]["message"]
    mock_registries["agent"].run.assert_not_awaited()


async def test_consult_unknown_persona_falls_back(
    mock_registries: dict, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Unknown persona → fallback to 'default', success path continues."""
    # Configure personas.get: raises KeyError for 'unknown', returns default for 'default'
    fake_personas = mock_registries["personas"]
    fake_default = mock_registries["persona"]

    def get_persona(name):
        if name == "unknown":
            raise KeyError(name)
        return fake_default

    fake_personas.get = MagicMock(side_effect=get_persona)

    result = await consult(agent="claude", prompt="x", persona="unknown")
    assert result["status"] == "success"
    assert result["persona"] == "default"  # fell back


async def test_consult_timeout(mock_registries: dict) -> None:
    """CLIAgentError with returncode=None → status=error, type=timeout."""
    mock_registries["agent"].run = AsyncMock(
        side_effect=CLIAgentError("timed out after 5.0s", returncode=None)
    )
    result = await consult(agent="claude", prompt="x", timeout_seconds=5.0)
    assert result["status"] == "error"
    assert result["error"]["type"] == "timeout"
    assert "timed out" in result["error"]["message"]
    assert result["error"]["returncode"] is None


async def test_consult_cli_error(mock_registries: dict) -> None:
    """CLIAgentError with non-None returncode → type=cli_error with stderr excerpt."""
    big_stderr = "x" * 1000
    mock_registries["agent"].run = AsyncMock(
        side_effect=CLIAgentError(
            "exited with status 2", returncode=2, stdout="", stderr=big_stderr
        )
    )
    result = await consult(agent="claude", prompt="x")
    assert result["status"] == "error"
    assert result["error"]["type"] == "cli_error"
    assert result["error"]["returncode"] == 2
    # stderr_excerpt is clamped to 500 chars
    assert len(result["error"]["stderr_excerpt"]) == 500


async def test_consult_unexpected_exception_caught(mock_registries: dict) -> None:
    """Generic exception → status=error, type=internal (server stays up)."""
    mock_registries["agent"].run = AsyncMock(
        side_effect=RuntimeError("totally unexpected")
    )
    result = await consult(agent="claude", prompt="x")
    assert result["status"] == "error"
    assert result["error"]["type"] == "internal"
    assert "unexpected" in result["error"]["message"].lower()


async def test_consult_server_not_initialized(monkeypatch: pytest.MonkeyPatch) -> None:
    """If registries are None (server bootstrap failed), tool returns error gracefully."""
    monkeypatch.setattr(server, "_AGENTS", None)
    monkeypatch.setattr(server, "_PERSONAS", None)
    result = await consult(agent="claude", prompt="x")
    assert result["status"] == "error"
    assert result["error"]["type"] == "server_not_initialized"


async def test_consult_passes_timeout(mock_registries: dict) -> None:
    """Custom timeout_seconds is forwarded to agent.run()."""
    await consult(agent="claude", prompt="x", timeout_seconds=42.0)
    kwargs = mock_registries["agent"].run.await_args.kwargs
    assert kwargs["timeout"] == 42.0
