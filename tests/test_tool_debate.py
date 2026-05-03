"""Integration tests for debate_* MCP tools (IT-003/D-01..D-04)."""

from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from consult_mcp import server
from consult_mcp.agents.base import AgentOutput
from consult_mcp.debate.archive import Archive
from consult_mcp.debate.state import CancellationRegistry, DebateStore
from consult_mcp.tools.debate_cancel import debate_cancel
from consult_mcp.tools.debate_list import debate_list
from consult_mcp.tools.debate_replay import debate_replay
from consult_mcp.tools.debate_start import debate_start
from consult_mcp.tools.debate_status import debate_status


@pytest.fixture(autouse=True)
def fresh_singletons(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(DebateStore, "_instance", None)
    monkeypatch.setattr(CancellationRegistry, "_instance", None)
    monkeypatch.setattr(Archive, "_instance", None)
    Archive.get(tmp_path / "archive.db")


@pytest.fixture
def mock_agents(monkeypatch: pytest.MonkeyPatch) -> dict:
    fake_persona = MagicMock()
    fake_persona.name = "default"
    fake_persona.system_prompt = "You are helpful."
    fake_personas = MagicMock()
    fake_personas.get = MagicMock(return_value=fake_persona)
    fake_personas.names = MagicMock(return_value=["default"])

    instances: dict[str, MagicMock] = {}
    for name in ("claude", "codex", "gemini"):
        a = MagicMock()
        a.run = AsyncMock(
            return_value=AgentOutput(
                content=f"resp from {name}", returncode=0, stdout="", stderr="",
                duration_seconds=0.01, sanitized_command=[name],
            )
        )
        instances[name] = a

    fake_agents = MagicMock()
    fake_agents.names = MagicMock(return_value=["claude", "codex", "gemini"])
    fake_agents.get = MagicMock(side_effect=lambda n: instances[n])

    monkeypatch.setattr(server, "_AGENTS", fake_agents)
    monkeypatch.setattr(server, "_PERSONAS", fake_personas)
    return {"instances": instances}


# ---- debate_start validation ----

async def test_start_returns_id_immediately(mock_agents: dict) -> None:
    result = await debate_start(agents=["claude", "codex"], topic="x", max_turns=2)
    assert result["status"] == "success"
    assert result["debate_id"]
    # Wait for loop to finish so background task doesn't leak.
    state = await DebateStore.get().get_by_id(result["debate_id"])
    if state.task_handle:
        await state.task_handle


async def test_start_rejects_too_few_agents(mock_agents: dict) -> None:
    result = await debate_start(agents=["claude"], topic="x")
    assert result["error"]["type"] == "invalid_agents_count"


async def test_start_rejects_too_many_agents(mock_agents: dict) -> None:
    result = await debate_start(agents=["a"] * 7, topic="x")
    assert result["error"]["type"] == "invalid_agents_count"


async def test_start_rejects_unknown_agent(mock_agents: dict) -> None:
    result = await debate_start(agents=["claude", "ghost"], topic="x")
    assert result["error"]["type"] == "unknown_agent"


async def test_start_rejects_invalid_max_turns(mock_agents: dict) -> None:
    result = await debate_start(agents=["claude", "codex"], topic="x", max_turns=1)
    assert result["error"]["type"] == "invalid_max_turns"


async def test_start_rejects_invalid_history_window(mock_agents: dict) -> None:
    result = await debate_start(
        agents=["claude", "codex"], topic="x", max_turns=5, history_window=99,
    )
    assert result["error"]["type"] == "invalid_history_window"


async def test_start_rejects_empty_topic(mock_agents: dict) -> None:
    result = await debate_start(agents=["claude", "codex"], topic="  ")
    assert result["error"]["type"] == "empty_input"


async def test_start_rejects_invalid_terminator(mock_agents: dict) -> None:
    result = await debate_start(
        agents=["claude", "codex"], topic="x", terminator="bogus_preset",
    )
    assert result["error"]["type"] == "invalid_terminator"


async def test_start_resource_limit_blocks_extras(
    mock_agents: dict, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When MAX_ACTIVE_DEBATES is reached, further starts return resource_limit."""
    monkeypatch.setenv("CONSULT_MCP_MAX_ACTIVE_DEBATES", "1")

    # Slow-running agent so the first debate stays "running" while we try the second.
    async def slow_run(prompt: str, system_prompt=None, timeout=None):
        await asyncio.sleep(0.5)
        return AgentOutput("x", 0, "", "", 0.5, [])

    for name in ("claude", "codex"):
        mock_agents["instances"][name].run = slow_run

    first = await debate_start(agents=["claude", "codex"], topic="t", max_turns=5)
    second = await debate_start(agents=["claude", "codex"], topic="t", max_turns=5)
    assert second["error"]["type"] == "resource_limit"

    # Cleanup: cancel the first so its task exits.
    await CancellationRegistry.get().request_cancel(first["debate_id"])
    s = await DebateStore.get().get_by_id(first["debate_id"])
    if s and s.task_handle:
        try:
            await asyncio.wait_for(s.task_handle, timeout=3.0)
        except asyncio.TimeoutError:
            s.task_handle.cancel()
            with pytest.raises((asyncio.CancelledError, Exception)):
                await s.task_handle


# ---- debate_status ----

async def test_status_returns_in_memory_state(mock_agents: dict) -> None:
    started = await debate_start(agents=["claude", "codex"], topic="t", max_turns=2)
    state_view = await debate_status(started["debate_id"])
    assert state_view["status"] == "success"
    assert state_view["debate_id"] == started["debate_id"]
    assert state_view["state"] in ("pending", "running", "completed")
    # Wait for completion before exiting the test.
    state = await DebateStore.get().get_by_id(started["debate_id"])
    if state.task_handle:
        await state.task_handle


async def test_status_unknown_returns_not_found(mock_agents: dict) -> None:
    result = await debate_status("ghost")
    assert result["error"]["type"] == "not_found"


async def test_status_falls_back_to_archive(mock_agents: dict) -> None:
    """After a debate finishes and is removed from memory, status reads from archive."""
    started = await debate_start(agents=["claude", "codex"], topic="t", max_turns=2)
    state = await DebateStore.get().get_by_id(started["debate_id"])
    await state.task_handle  # wait for loop
    # Loop already archived in finally. Now drop from memory:
    await DebateStore.get().remove(started["debate_id"])

    fetched = await debate_status(started["debate_id"])
    assert fetched["status"] == "success"
    assert fetched["state"] == "completed"
    assert fetched["turn_count"] == 2


# ---- debate_cancel ----

async def test_cancel_running_debate(mock_agents: dict) -> None:
    """Cancellation request lands as terminated_by=cancel."""
    async def slow_run(prompt: str, system_prompt=None, timeout=None):
        await asyncio.sleep(0.3)
        return AgentOutput("x", 0, "", "", 0.3, [])

    for name in ("claude", "codex"):
        mock_agents["instances"][name].run = slow_run

    started = await debate_start(agents=["claude", "codex"], topic="t", max_turns=10)
    # Brief moment for loop to enter running state.
    await asyncio.sleep(0.05)
    cancel_result = await debate_cancel(started["debate_id"])
    assert cancel_result["status"] == "success"
    assert cancel_result["already_finished"] is False

    state = await DebateStore.get().get_by_id(started["debate_id"])
    await state.task_handle
    assert state.state == "cancelled"
    assert state.terminated_by == "cancel"


async def test_cancel_already_finished(mock_agents: dict) -> None:
    started = await debate_start(agents=["claude", "codex"], topic="t", max_turns=2)
    state = await DebateStore.get().get_by_id(started["debate_id"])
    await state.task_handle  # let it complete
    cancel_result = await debate_cancel(started["debate_id"])
    assert cancel_result["already_finished"] is True
    assert cancel_result["final_state"] == "completed"


async def test_cancel_unknown(mock_agents: dict) -> None:
    result = await debate_cancel("ghost")
    assert result["error"]["type"] == "not_found"


# ---- debate_list / debate_replay ----

async def test_list_includes_active_debate(mock_agents: dict) -> None:
    started = await debate_start(agents=["claude", "codex"], topic="t1", max_turns=2)
    listing = await debate_list(active_only=False)
    ids = [d["debate_id"] for d in listing["debates"]]
    assert started["debate_id"] in ids
    state = await DebateStore.get().get_by_id(started["debate_id"])
    if state.task_handle:
        await state.task_handle


async def test_list_active_only_excludes_completed(mock_agents: dict) -> None:
    started = await debate_start(agents=["claude", "codex"], topic="t", max_turns=2)
    state = await DebateStore.get().get_by_id(started["debate_id"])
    await state.task_handle
    # Now finished — active_only filter should exclude it.
    listing = await debate_list(active_only=True)
    ids = [d["debate_id"] for d in listing["debates"]]
    assert started["debate_id"] not in ids


async def test_replay_in_memory(mock_agents: dict) -> None:
    started = await debate_start(agents=["claude", "codex"], topic="t", max_turns=2)
    state = await DebateStore.get().get_by_id(started["debate_id"])
    await state.task_handle
    replay = await debate_replay(started["debate_id"])
    assert replay["status"] == "success"
    assert replay["turn_count"] == 2


async def test_replay_falls_back_to_archive(mock_agents: dict) -> None:
    started = await debate_start(agents=["claude", "codex"], topic="t", max_turns=2)
    state = await DebateStore.get().get_by_id(started["debate_id"])
    await state.task_handle
    await DebateStore.get().remove(started["debate_id"])
    replay = await debate_replay(started["debate_id"])
    assert replay["status"] == "success"
    assert replay["turn_count"] == 2


async def test_replay_unknown_returns_not_found(mock_agents: dict) -> None:
    result = await debate_replay("ghost")
    assert result["error"]["type"] == "not_found"
