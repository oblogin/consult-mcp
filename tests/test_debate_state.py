"""Unit tests for DebateState / DebateTurn (IT-003/A-01)."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from consult_mcp.debate.state import (
    DEBATE_STATES,
    TERMINATED_BY_VALUES,
    DebateState,
    DebateTurn,
    new_debate_id,
)


def _make_state(**overrides) -> DebateState:
    defaults = {
        "id": new_debate_id(),
        "agents": ["claude", "codex"],
        "topic": "Should we use GAS?",
        "persona": "default",
        "max_turns": 10,
        "history_window": 6,
        "terminator_spec": "any",
        "timeout_seconds_per_turn": 120.0,
        "started_at": datetime(2026, 5, 3, 12, 0, tzinfo=timezone.utc),
    }
    defaults.update(overrides)
    return DebateState(**defaults)


# ---- new_debate_id ----

def test_new_debate_id_is_hex_uuid() -> None:
    a = new_debate_id()
    b = new_debate_id()
    assert a != b
    assert len(a) == 32
    assert all(c in "0123456789abcdef" for c in a)


# ---- enum constants ----

def test_debate_states_constant_canonical() -> None:
    assert "pending" in DEBATE_STATES
    assert "completed" in DEBATE_STATES
    assert "cancelled" in DEBATE_STATES
    assert "error" in DEBATE_STATES


def test_terminated_by_values_includes_expected() -> None:
    for v in ("max_turns", "done", "cancel", "all_slots_down", "stale"):
        assert v in TERMINATED_BY_VALUES


# ---- DebateState init ----

def test_state_default_state_pending() -> None:
    s = _make_state()
    assert s.state == "pending"


def test_state_slot_down_initialized_to_match_agents() -> None:
    s = _make_state(agents=["a", "b", "c"])
    assert s.slot_down == [False, False, False]


def test_state_rejects_invalid_state() -> None:
    with pytest.raises(ValueError):
        _make_state(state="banana")


def test_state_rejects_invalid_terminated_by() -> None:
    with pytest.raises(ValueError):
        _make_state(terminated_by="banana")


def test_state_rejects_mismatched_slot_down_length() -> None:
    with pytest.raises(ValueError):
        _make_state(agents=["a", "b"], slot_down=[True])


# ---- DebateTurn roundtrip ----

def test_turn_roundtrip() -> None:
    t = DebateTurn(
        index=0, role="claude", speaker_idx=0, response="hello",
        duration_seconds=1.5, succeeded=True,
    )
    d = t.to_dict()
    t2 = DebateTurn.from_dict(d)
    assert t2 == t


def test_turn_roundtrip_with_error() -> None:
    t = DebateTurn(
        index=2, role="codex", speaker_idx=1, response="",
        duration_seconds=0.0, succeeded=False, error="timeout",
    )
    t2 = DebateTurn.from_dict(t.to_dict())
    assert t2 == t


# ---- DebateState archive roundtrip ----

def test_state_archive_roundtrip_minimal() -> None:
    s = _make_state()
    d = s.to_archive_dict()
    s2 = DebateState.from_archive_dict(d)
    assert s2.id == s.id
    assert s2.agents == s.agents
    assert s2.topic == s.topic
    assert s2.persona == s.persona
    assert s2.max_turns == s.max_turns
    assert s2.history_window == s.history_window
    assert s2.timeout_seconds_per_turn == s.timeout_seconds_per_turn
    assert s2.started_at == s.started_at
    assert s2.state == s.state


def test_state_archive_roundtrip_with_transcript() -> None:
    s = _make_state(state="completed", terminated_by="max_turns")
    s.finished_at = datetime(2026, 5, 3, 12, 5, tzinfo=timezone.utc)
    s.transcript = [
        DebateTurn(0, "claude", 0, "first", 1.0, True),
        DebateTurn(1, "codex", 1, "second", 2.5, True),
    ]
    d = s.to_archive_dict()
    s2 = DebateState.from_archive_dict(d)
    assert len(s2.transcript) == 2
    assert s2.transcript[0].response == "first"
    assert s2.transcript[1].duration_seconds == 2.5
    assert s2.terminated_by == "max_turns"
    assert s2.finished_at == s.finished_at


def test_state_archive_excludes_runtime_fields() -> None:
    """task_handle and terminator are not in to_archive_dict output."""
    s = _make_state()
    s.task_handle = "fake-task"
    s.terminator = "fake-terminator-tree"
    d = s.to_archive_dict()
    assert "task_handle" not in d
    assert "terminator" not in d


def test_state_archive_dict_contains_dict_terminator_spec() -> None:
    """terminator_spec can be a JSON dict, not just a string preset."""
    spec = {"and": ["max_turns", "done"]}
    s = _make_state(terminator_spec=spec)
    d = s.to_archive_dict()
    assert d["terminator_spec"] == spec
    s2 = DebateState.from_archive_dict(d)
    assert s2.terminator_spec == spec


def test_state_archive_handles_z_suffixed_timestamp() -> None:
    """ISO timestamp with trailing 'Z' (UTC) is parsed correctly."""
    s = _make_state()
    d = s.to_archive_dict()
    # Replace the +00:00 suffix with Z to simulate older or alternate serializers.
    d["started_at"] = s.started_at.isoformat().replace("+00:00", "Z")
    s2 = DebateState.from_archive_dict(d)
    assert s2.started_at == s.started_at
