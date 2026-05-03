"""Unit tests for round-robin debate loop + history truncation (IT-003/C-01 + C-02)."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest

from consult_mcp import server
from consult_mcp.agents.base import AgentOutput, CLIAgentError
from consult_mcp.debate.loop import build_turn_prompt, run_debate_loop
from consult_mcp.debate.state import (
    CancellationRegistry,
    DebateState,
    DebateTurn,
    new_debate_id,
)


@pytest.fixture(autouse=True)
def reset_singletons(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(CancellationRegistry, "_instance", None)


@pytest.fixture
def stub_archive(monkeypatch: pytest.MonkeyPatch) -> list[DebateState]:
    """Capture archive_save calls without touching SQLite (E-01/E-02 not always built)."""
    captured: list[DebateState] = []

    async def fake_save(state: DebateState) -> None:
        captured.append(state)

    monkeypatch.setattr("consult_mcp.debate.loop.archive_save", fake_save)
    return captured


def _make_state(
    *,
    agents: list[str] | None = None,
    max_turns: int = 3,
    history_window: int = 4,
    terminator_spec: str = "any",
    persona: str = "default",
) -> DebateState:
    return DebateState(
        id=new_debate_id(),
        agents=list(agents or ["claude", "codex", "gemini"]),
        topic="topic",
        persona=persona,
        max_turns=max_turns,
        history_window=history_window,
        terminator_spec=terminator_spec,
        timeout_seconds_per_turn=60.0,
        started_at=datetime.now(timezone.utc),
    )


def _mock_agents_personas(
    monkeypatch: pytest.MonkeyPatch,
    agent_factories: dict[str, callable] | None = None,
) -> dict:
    fake_persona = MagicMock()
    fake_persona.name = "default"
    fake_persona.system_prompt = "You are helpful."

    fake_personas = MagicMock()
    fake_personas.get = MagicMock(return_value=fake_persona)
    fake_personas.names = MagicMock(return_value=["default"])

    instances: dict[str, MagicMock] = {}
    for name in ("claude", "codex", "gemini"):
        a = MagicMock()
        if agent_factories and name in agent_factories:
            a.run = agent_factories[name]
        else:
            a.run = AsyncMock(
                return_value=AgentOutput(
                    content=f"resp from {name}", returncode=0, stdout="", stderr="",
                    duration_seconds=0.05, sanitized_command=[name],
                )
            )
        instances[name] = a

    fake_agents = MagicMock()
    fake_agents.names = MagicMock(return_value=["claude", "codex", "gemini"])
    fake_agents.get = MagicMock(side_effect=lambda n: instances[n])

    monkeypatch.setattr(server, "_AGENTS", fake_agents)
    monkeypatch.setattr(server, "_PERSONAS", fake_personas)

    return {"instances": instances, "personas": fake_personas, "persona": fake_persona}


# ---- build_turn_prompt (C-02) ----

def test_prompt_empty_transcript_no_conversation_section() -> None:
    state = _make_state()
    prompt = build_turn_prompt(state, speaker_idx=0, turn_idx=0)
    assert "## Topic\ntopic" in prompt
    assert "Conversation so far" not in prompt
    assert "Turn 1 of up to 3" in prompt
    assert "DONE" in prompt


def test_prompt_full_transcript_within_window() -> None:
    state = _make_state(history_window=8)
    state.transcript = [
        DebateTurn(i, ["claude", "codex", "gemini"][i % 3], i % 3,
                   f"r{i}", 0.1, True)
        for i in range(3)
    ]
    prompt = build_turn_prompt(state, speaker_idx=0, turn_idx=3)
    for i in range(3):
        assert f"Turn {i + 1}" in prompt
        assert f"r{i}" in prompt
    assert "earlier turn" not in prompt  # no omission marker


def test_prompt_truncation_keeps_first_and_last_n_minus_1() -> None:
    """transcript=10, window=4 → first + last 3 + omission marker."""
    state = _make_state(history_window=4)
    state.transcript = [
        DebateTurn(i, "x", 0, f"r{i}", 0.1, True) for i in range(10)
    ]
    prompt = build_turn_prompt(state, speaker_idx=0, turn_idx=10)
    assert "r0" in prompt        # first turn kept
    assert "r7" in prompt        # last 3 (turns 8, 9, 10 — indices 7,8,9)
    assert "r8" in prompt
    assert "r9" in prompt
    # Middle turns omitted.
    for missing in ("r1", "r2", "r3", "r4", "r5", "r6"):
        assert missing not in prompt
    assert "6 earlier turns omitted" in prompt


def test_prompt_omission_singular_grammar() -> None:
    """N-W=1 should produce 'earlier turn omitted' (no 's')."""
    state = _make_state(history_window=2)
    state.transcript = [
        DebateTurn(0, "x", 0, "first", 0.1, True),
        DebateTurn(1, "y", 0, "second", 0.1, True),
        DebateTurn(2, "z", 0, "third", 0.1, True),
    ]
    prompt = build_turn_prompt(state, speaker_idx=0, turn_idx=3)
    assert "1 earlier turn omitted" in prompt


def test_prompt_failed_turns_show_no_response_marker() -> None:
    state = _make_state()
    state.transcript = [
        DebateTurn(0, "x", 0, "", 0.0, False, error="timeout"),
    ]
    prompt = build_turn_prompt(state, speaker_idx=0, turn_idx=1)
    assert "(no response)" in prompt


# ---- run_debate_loop (C-01) ----

async def test_loop_completes_max_turns(
    stub_archive: list, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _mock_agents_personas(monkeypatch)
    state = _make_state(max_turns=3)
    await run_debate_loop(state)
    assert state.state == "completed"
    assert state.terminated_by == "max_turns"
    assert len(state.transcript) == 3
    assert state.finished_at is not None
    assert stub_archive == [state]  # archive_save called exactly once


async def test_loop_done_marker_terminates_early(
    stub_archive: list, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When an agent emits DONE on turn 2, loop stops there."""

    call_count = {"n": 0}

    async def maybe_done(prompt: str, system_prompt=None, timeout=None):
        call_count["n"] += 1
        text = "agreed. DONE" if call_count["n"] == 2 else "more thoughts"
        return AgentOutput(
            content=text, returncode=0, stdout="", stderr="",
            duration_seconds=0.05, sanitized_command=[],
        )

    _mock_agents_personas(
        monkeypatch,
        agent_factories=dict.fromkeys(("claude", "codex", "gemini"), maybe_done),
    )
    state = _make_state(max_turns=10)
    await run_debate_loop(state)
    assert state.state == "completed"
    assert state.terminated_by == "done"
    assert len(state.transcript) == 2


async def test_loop_external_cancel_aborts(
    stub_archive: list, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """request_cancel before loop start → terminated_by=cancel."""
    _mock_agents_personas(monkeypatch)
    state = _make_state(max_turns=10)

    cancel = CancellationRegistry.get()
    snapshot = cancel.snapshot(state.id)
    state.cancel_generation_at_start = snapshot
    await cancel.request_cancel(state.id)

    await run_debate_loop(state)
    assert state.state == "cancelled"
    assert state.terminated_by == "cancel"
    assert state.transcript == []  # didn't even start a turn


async def test_loop_all_slots_down_marks_error(
    stub_archive: list, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Every agent raises CLIAgentError → state=error, terminated_by=all_slots_down."""

    async def always_fail(prompt: str, system_prompt=None, timeout=None):
        raise CLIAgentError("dead", returncode=2, stderr="x")

    _mock_agents_personas(
        monkeypatch,
        agent_factories=dict.fromkeys(("claude", "codex", "gemini"), always_fail),
    )
    state = _make_state(agents=["claude", "codex", "gemini"], max_turns=20)
    await run_debate_loop(state)
    assert state.state == "error"
    assert state.terminated_by == "all_slots_down"
    # Three failed attempts (one per slot) before all-down detected.
    assert len(state.transcript) == 3
    assert all(not t.succeeded for t in state.transcript)


async def test_loop_partial_failure_continues_with_other_agents(
    stub_archive: list, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Codex crashes; claude+gemini continue rotating → completed normally."""

    async def codex_fails(prompt: str, system_prompt=None, timeout=None):
        raise CLIAgentError("dead", returncode=2)

    _mock_agents_personas(monkeypatch, agent_factories={"codex": codex_fails})
    state = _make_state(max_turns=4, agents=["claude", "codex", "gemini"])
    await run_debate_loop(state)
    assert state.state == "completed"
    # First turn fails on whoever spoke, slot marked down. Subsequent turns rotate
    # past the down slot. We just need: at least one failure recorded, others succeed.
    failures = [t for t in state.transcript if not t.succeeded]
    successes = [t for t in state.transcript if t.succeeded]
    assert len(failures) >= 1
    assert len(successes) >= 1


async def test_loop_asyncio_cancelled_propagates_and_records_state(
    stub_archive: list, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """asyncio.Task cancellation → state=cancelled, exception re-raised."""

    async def slow(prompt: str, system_prompt=None, timeout=None):
        await asyncio.sleep(10)
        return AgentOutput("x", 0, "", "", 10.0, [])

    _mock_agents_personas(
        monkeypatch,
        agent_factories=dict.fromkeys(("claude", "codex", "gemini"), slow),
    )
    state = _make_state(max_turns=5)

    task = asyncio.create_task(run_debate_loop(state))
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert state.state == "cancelled"
    assert state.terminated_by == "cancel"
    assert state.finished_at is not None


async def test_loop_unknown_persona_falls_back_to_default(
    stub_archive: list, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """If state.persona is unknown, loop uses 'default'."""
    fakes = _mock_agents_personas(monkeypatch)
    default = fakes["persona"]

    def get_persona(name: str):
        if name == "ghost":
            raise KeyError(name)
        return default

    fakes["personas"].get = MagicMock(side_effect=get_persona)

    state = _make_state(persona="ghost", max_turns=1)
    await run_debate_loop(state)
    assert state.state == "completed"
    # First agent.run was called with default's system_prompt.
    kwargs = fakes["instances"]["claude"].run.await_args.kwargs
    assert kwargs["system_prompt"] == "You are helpful."
