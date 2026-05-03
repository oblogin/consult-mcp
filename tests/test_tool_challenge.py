"""Unit tests for ``challenge`` MCP tool (IT-002/B-02)."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from consult_mcp import server
from consult_mcp.agents.base import AgentOutput
from consult_mcp.tools.challenge import _CHALLENGE_PERSONA, challenge


@pytest.fixture
def mock_registries(monkeypatch: pytest.MonkeyPatch) -> dict:
    fake_persona = MagicMock()
    fake_persona.name = "skeptic"
    fake_persona.system_prompt = "Push back."

    fake_personas = MagicMock()
    fake_personas.get = MagicMock(return_value=fake_persona)
    fake_personas.names = MagicMock(return_value=["default", "skeptic"])

    fake_agent = MagicMock()
    fake_agent.run = AsyncMock(
        return_value=AgentOutput(
            content="counter-arguments...", returncode=0, stdout="", stderr="",
            duration_seconds=0.05, sanitized_command=["claude"],
        )
    )
    fake_agents = MagicMock()
    fake_agents.get = MagicMock(return_value=fake_agent)
    fake_agents.names = MagicMock(return_value=["claude", "codex", "gemini"])

    monkeypatch.setattr(server, "_AGENTS", fake_agents)
    monkeypatch.setattr(server, "_PERSONAS", fake_personas)

    return {"agent": fake_agent, "personas": fake_personas}


async def test_challenge_returns_response(mock_registries: dict) -> None:
    result = await challenge(agent="claude", claim="GAS is always best for inventory")
    assert result["status"] == "success"
    assert result["agent"] == "claude"
    assert result["persona"] == "skeptic"
    assert result["response"] == "counter-arguments..."


async def test_challenge_uses_skeptic_persona(mock_registries: dict) -> None:
    """challenge() always uses persona='skeptic'."""
    await challenge(agent="claude", claim="x")
    # Verify run was called with skeptic's system prompt.
    kwargs = mock_registries["agent"].run.await_args.kwargs
    assert kwargs["system_prompt"] == "Push back."


async def test_challenge_prompt_contains_pushback_instruction(mock_registries: dict) -> None:
    await challenge(agent="claude", claim="my hypothesis")
    prompt = mock_registries["agent"].run.await_args.kwargs["prompt"]
    assert "my hypothesis" in prompt
    assert "Push back" in prompt
    assert "Don't reflexively agree" in prompt


async def test_challenge_empty_claim(mock_registries: dict) -> None:
    result = await challenge(agent="claude", claim="   ")
    assert result["status"] == "error"
    assert result["error"]["type"] == "empty_input"


async def test_challenge_missing_skeptic_persona(mock_registries: dict) -> None:
    """If skeptic persona was somehow removed, return clear error."""
    mock_registries["personas"].names = MagicMock(return_value=["default"])
    result = await challenge(agent="claude", claim="x")
    assert result["status"] == "error"
    assert result["error"]["type"] == "missing_persona"


async def test_challenge_unknown_agent(mock_registries: dict) -> None:
    result = await challenge(agent="ghost", claim="x")
    assert result["status"] == "error"
    assert result["error"]["type"] == "unknown_agent"


async def test_challenge_server_not_initialized(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(server, "_AGENTS", None)
    monkeypatch.setattr(server, "_PERSONAS", None)
    result = await challenge(agent="claude", claim="x")
    assert result["error"]["type"] == "server_not_initialized"


def test_challenge_persona_constant_is_skeptic() -> None:
    """Sanity: hardcoded persona name is 'skeptic'."""
    assert _CHALLENGE_PERSONA == "skeptic"
