"""Unit tests for the ``consensus`` MCP tool (IT-002/B-01)."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from consult_mcp import server
from consult_mcp.agents.base import AgentOutput
from consult_mcp.tools.consensus import consensus


@pytest.fixture
def mock_registries(monkeypatch: pytest.MonkeyPatch) -> dict:
    fake_persona = MagicMock()
    fake_persona.name = "default"
    fake_persona.system_prompt = "x"

    fake_personas = MagicMock()
    fake_personas.get = MagicMock(return_value=fake_persona)
    fake_personas.names = MagicMock(return_value=["default"])

    instances: dict[str, MagicMock] = {}
    for name in ("claude", "codex", "gemini"):
        a = MagicMock()
        a.run = AsyncMock(
            return_value=AgentOutput(
                content=f"verdict from {name}", returncode=0,
                stdout="", stderr="", duration_seconds=0.05, sanitized_command=[name],
            )
        )
        instances[name] = a

    fake_agents = MagicMock()
    fake_agents.names = MagicMock(return_value=["claude", "codex", "gemini"])
    fake_agents.get = MagicMock(side_effect=lambda n: instances[n])

    monkeypatch.setattr(server, "_AGENTS", fake_agents)
    monkeypatch.setattr(server, "_PERSONAS", fake_personas)

    return {"instances": instances}


# ---- happy paths ----

async def test_consensus_no_stances(mock_registries: dict) -> None:
    """All agents get the same prompt; no stance prefix injected."""
    result = await consensus(
        agents=["claude", "codex"],
        question="Should we use GAS for inventory?",
    )
    assert result["status"] == "success"
    assert len(result["votes"]) == 2
    assert "synthesis" not in result

    # Verify prompts were the question only (no stance prefix).
    for name in ("claude", "codex"):
        prompt = mock_registries["instances"][name].run.await_args.kwargs["prompt"]
        assert prompt == "Should we use GAS for inventory?"


async def test_consensus_with_stances_injects_prefixes(mock_registries: dict) -> None:
    await consensus(
        agents=["claude", "codex", "gemini"],
        question="Use GAS?",
        stances=["for", "against", "neutral"],
    )
    prompts = {
        name: mock_registries["instances"][name].run.await_args.kwargs["prompt"]
        for name in ("claude", "codex", "gemini")
    }
    assert "FOR the proposition" in prompts["claude"]
    assert "AGAINST" in prompts["codex"]
    assert "balanced analysis" in prompts["gemini"]
    # All should still contain the question itself.
    for p in prompts.values():
        assert "Use GAS?" in p


async def test_consensus_stance_recorded_in_metadata(mock_registries: dict) -> None:
    """Each vote's metadata.stance reflects what was assigned."""
    result = await consensus(
        agents=["claude", "codex"],
        question="Q?",
        stances=["for", "against"],
    )
    stances_seen = [v["metadata"]["stance"] for v in result["votes"]]
    assert stances_seen == ["for", "against"]


async def test_consensus_with_synthesizer(mock_registries: dict) -> None:
    """Synthesizer adds a synthesis dict to the response."""
    result = await consensus(
        agents=["claude", "codex"],
        question="Q?",
        synthesizer="gemini",
    )
    assert "synthesis" in result
    assert result["synthesis"]["status"] == "success"
    # Synthesis prompt should reference both votes.
    synth_prompt = mock_registries["instances"]["gemini"].run.await_args.kwargs["prompt"]
    assert "verdict from claude" in synth_prompt
    assert "verdict from codex" in synth_prompt
    assert "Synthesize" in synth_prompt


# ---- validation ----

async def test_consensus_empty_agents(mock_registries: dict) -> None:
    result = await consensus(agents=[], question="q?")
    assert result["error"]["type"] == "empty_input"


async def test_consensus_empty_question(mock_registries: dict) -> None:
    result = await consensus(agents=["claude"], question="   ")
    assert result["error"]["type"] == "empty_input"


async def test_consensus_stances_length_mismatch(mock_registries: dict) -> None:
    result = await consensus(
        agents=["claude", "codex"],
        question="q",
        stances=["for"],
    )
    assert result["error"]["type"] == "stances_mismatch"


async def test_consensus_invalid_stance(mock_registries: dict) -> None:
    result = await consensus(
        agents=["claude"],
        question="q",
        stances=["unknown"],
    )
    assert result["error"]["type"] == "invalid_stance"


async def test_consensus_server_not_initialized(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(server, "_AGENTS", None)
    monkeypatch.setattr(server, "_PERSONAS", None)
    result = await consensus(agents=["claude"], question="q")
    assert result["error"]["type"] == "server_not_initialized"


# ---- partial / error rollups ----

async def test_consensus_synthesis_on_partial_failure(
    mock_registries: dict,
) -> None:
    """One vote failed but synthesizer ran → top-level partial with synthesis success."""
    from consult_mcp.agents.base import CLIAgentError
    mock_registries["instances"]["codex"].run = AsyncMock(
        side_effect=CLIAgentError("dead", returncode=2)
    )
    result = await consensus(
        agents=["claude", "codex"],
        question="q",
        synthesizer="gemini",
    )
    assert result["status"] == "partial"
    assert result["synthesis"]["status"] == "success"
