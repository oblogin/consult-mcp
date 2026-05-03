"""Unit tests for the ``consult_parallel`` MCP tool (D-03)."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from consult_mcp import server
from consult_mcp.agents.base import AgentOutput, CLIAgentError
from consult_mcp.tools.consult_parallel import consult_parallel


@pytest.fixture
def mock_registries(monkeypatch: pytest.MonkeyPatch) -> dict:
    fake_persona = MagicMock()
    fake_persona.name = "default"
    fake_persona.system_prompt = "You are helpful."

    fake_personas = MagicMock()
    fake_personas.get = MagicMock(return_value=fake_persona)
    fake_personas.names = MagicMock(return_value=["default", "architect"])

    # Pre-create all three agent instances so tests can configure them deterministically.
    agent_instances: dict[str, MagicMock] = {}
    for name in ("claude", "codex", "gemini"):
        a = MagicMock()
        a.run = AsyncMock(
            return_value=AgentOutput(
                content=f"answer from {name}",
                returncode=0,
                stdout=f"answer from {name}",
                stderr="",
                duration_seconds=0.1,
                sanitized_command=[name],
            )
        )
        agent_instances[name] = a

    fake_agents = MagicMock()
    fake_agents.names = MagicMock(return_value=["claude", "codex", "gemini"])
    fake_agents.get = MagicMock(side_effect=lambda n: agent_instances[n])

    monkeypatch.setattr(server, "_AGENTS", fake_agents)
    monkeypatch.setattr(server, "_PERSONAS", fake_personas)

    return {"agents": fake_agents, "personas": fake_personas, "instances": agent_instances}


async def test_parallel_success_three_agents(mock_registries: dict) -> None:
    """All three agents succeed → status=success, three responses."""
    result = await consult_parallel(
        agents=["claude", "codex", "gemini"],
        prompt="What is 2+2?",
    )
    assert result["status"] == "success"
    assert result["summary"]["total"] == 3
    assert result["summary"]["succeeded"] == 3
    assert result["summary"]["failed"] == 0
    assert len(result["responses"]) == 3
    # Order preserved
    assert [r["agent"] for r in result["responses"]] == ["claude", "codex", "gemini"]
    for r in result["responses"]:
        assert r["status"] == "success"
        assert "response" in r


async def test_parallel_empty_agents(mock_registries: dict) -> None:
    result = await consult_parallel(agents=[], prompt="x")
    assert result["status"] == "error"
    assert result["error"]["type"] == "empty_agents"


async def test_parallel_partial_failure(mock_registries: dict) -> None:
    """One agent fails → status=partial, others still succeed."""
    codex = mock_registries["instances"]["codex"]
    codex.run = AsyncMock(
        side_effect=CLIAgentError("crashed", returncode=2, stdout="", stderr="boom")
    )

    result = await consult_parallel(
        agents=["claude", "codex", "gemini"],
        prompt="x",
    )
    assert result["status"] == "partial"
    assert result["summary"]["succeeded"] == 2
    assert result["summary"]["failed"] == 1
    codex_entry = next(r for r in result["responses"] if r["agent"] == "codex")
    assert codex_entry["status"] == "error"
    assert codex_entry["error"]["type"] == "cli_error"
    assert codex_entry["error"]["returncode"] == 2


async def test_parallel_all_fail(mock_registries: dict) -> None:
    """All agents fail → status=error."""
    for name in ("claude", "codex", "gemini"):
        mock_registries["instances"][name].run = AsyncMock(
            side_effect=CLIAgentError("dead", returncode=1, stderr="x")
        )

    result = await consult_parallel(agents=["claude", "codex", "gemini"], prompt="x")
    assert result["status"] == "error"
    assert result["summary"]["succeeded"] == 0
    assert result["summary"]["failed"] == 3


async def test_parallel_unknown_agent_in_list(mock_registries: dict) -> None:
    """Invalid agent name in list → its entry is error, others continue."""
    result = await consult_parallel(
        agents=["claude", "ghost"],
        prompt="x",
    )
    assert result["status"] == "partial"
    ghost = next(r for r in result["responses"] if r["agent"] == "ghost")
    assert ghost["status"] == "error"
    assert ghost["error"]["type"] == "unknown_agent"


async def test_parallel_duplicate_agents_not_deduplicated(mock_registries: dict) -> None:
    """Duplicate agents → both run independently (variant prompts pattern)."""
    result = await consult_parallel(agents=["claude", "claude"], prompt="x")
    assert result["status"] == "success"
    assert result["summary"]["total"] == 2
    assert all(r["agent"] == "claude" for r in result["responses"])


async def test_parallel_timeout_per_branch(mock_registries: dict) -> None:
    """Timeout in one branch → that branch error.type=timeout."""
    claude = mock_registries["instances"]["claude"]
    claude.run = AsyncMock(side_effect=CLIAgentError("timed out", returncode=None))

    result = await consult_parallel(agents=["claude", "codex"], prompt="x")
    assert result["status"] == "partial"
    claude_entry = next(r for r in result["responses"] if r["agent"] == "claude")
    assert claude_entry["error"]["type"] == "timeout"


async def test_parallel_unknown_persona_falls_back(
    mock_registries: dict, monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_personas = mock_registries["personas"]
    default = fake_personas.get.return_value

    def get_persona(name):
        if name == "unknown":
            raise KeyError(name)
        return default

    fake_personas.get = MagicMock(side_effect=get_persona)

    result = await consult_parallel(agents=["claude"], prompt="x", persona="unknown")
    assert result["status"] == "success"


async def test_parallel_server_not_initialized(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(server, "_AGENTS", None)
    monkeypatch.setattr(server, "_PERSONAS", None)
    result = await consult_parallel(agents=["claude"], prompt="x")
    assert result["status"] == "error"
    assert result["error"]["type"] == "server_not_initialized"


async def test_parallel_summary_metrics(mock_registries: dict) -> None:
    """summary.wall_time_seconds and max_duration_seconds present and sane."""
    result = await consult_parallel(agents=["claude", "codex"], prompt="x")
    s = result["summary"]
    assert s["wall_time_seconds"] >= 0
    assert s["max_duration_seconds"] >= 0
    # max_duration should be ≤ wall_time + tolerance (parallel = max, not sum)
    assert s["max_duration_seconds"] <= s["wall_time_seconds"] + 0.5
