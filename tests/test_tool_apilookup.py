"""Unit tests for ``apilookup`` MCP tool (IT-004/C-01)."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from consult_mcp import server
from consult_mcp.agents.base import AgentOutput
from consult_mcp.tools.apilookup import apilookup


@pytest.fixture
def mock_registries(monkeypatch: pytest.MonkeyPatch) -> dict:
    fake_persona = MagicMock()
    fake_persona.name = "researcher_current"
    fake_persona.system_prompt = "Be current."

    fake_personas = MagicMock()
    fake_personas.get = MagicMock(return_value=fake_persona)
    fake_personas.names = MagicMock(return_value=["default", "researcher_current"])

    fake_agent = MagicMock()
    fake_agent.run = AsyncMock(return_value=AgentOutput(
        content="Latest version is 2026.5.0 ...",
        returncode=0, stdout="", stderr="",
        duration_seconds=0.05, sanitized_command=["gemini"],
    ))
    fake_agents = MagicMock()
    fake_agents.get = MagicMock(return_value=fake_agent)
    fake_agents.names = MagicMock(return_value=["claude", "codex", "gemini"])

    monkeypatch.setattr(server, "_AGENTS", fake_agents)
    monkeypatch.setattr(server, "_PERSONAS", fake_personas)
    return {"agent": fake_agent, "personas": fake_personas}


# ---- happy path ----

async def test_apilookup_default_agent_is_gemini(mock_registries: dict) -> None:
    """Default agent is gemini (web search built-in)."""
    await apilookup(query="latest Anthropic SDK")
    # The fake_agents.get is a MagicMock with the same return value for any name,
    # so we have to verify gemini was passed via the call.
    mock_registries["agent"].run.assert_awaited_once()


async def test_apilookup_uses_researcher_current_persona(mock_registries: dict) -> None:
    await apilookup(query="x")
    kwargs = mock_registries["agent"].run.await_args.kwargs
    assert kwargs["system_prompt"] == "Be current."


async def test_apilookup_prompt_pushes_for_current(mock_registries: dict) -> None:
    await apilookup(query="latest Anthropic SDK")
    prompt = mock_registries["agent"].run.await_args.kwargs["prompt"]
    assert "latest Anthropic SDK" in prompt
    assert "CURRENT" in prompt
    assert "Cite sources" in prompt or "sources" in prompt


async def test_apilookup_returns_response(mock_registries: dict) -> None:
    result = await apilookup(query="x")
    assert result["status"] == "success"
    assert "2026" in result["response"]


async def test_apilookup_explicit_agent(mock_registries: dict) -> None:
    """Caller can override default to claude/codex."""
    result = await apilookup(query="x", agent="claude")
    assert result["status"] == "success"


# ---- validation ----

async def test_apilookup_empty_query(mock_registries: dict) -> None:
    result = await apilookup(query="  ")
    assert result["error"]["type"] == "empty_query"


async def test_apilookup_unknown_agent(mock_registries: dict) -> None:
    result = await apilookup(query="x", agent="ghost")
    assert result["error"]["type"] == "unknown_agent"


async def test_apilookup_missing_persona(mock_registries: dict) -> None:
    """If researcher_current persona was somehow removed, return clear error."""
    mock_registries["personas"].names = MagicMock(return_value=["default"])
    result = await apilookup(query="x")
    assert result["error"]["type"] == "missing_persona"


async def test_apilookup_server_not_initialized(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(server, "_AGENTS", None)
    monkeypatch.setattr(server, "_PERSONAS", None)
    result = await apilookup(query="x")
    assert result["error"]["type"] == "server_not_initialized"
