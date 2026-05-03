"""Unit tests for SQLite archive (IT-003/E-01 + E-02)."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest

from consult_mcp.debate.archive import (
    SCHEMA_VERSION,
    Archive,
    archive_delete,
    archive_list,
    archive_load,
    archive_save,
)
from consult_mcp.debate.state import DebateState, DebateTurn, new_debate_id


@pytest.fixture
def fresh_archive(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Archive:
    """Per-test SQLite db; reset the singleton."""
    db_path = tmp_path / "archive.db"
    monkeypatch.setattr(Archive, "_instance", None)
    return Archive.get(db_path)


def _make_state(
    *,
    state: str = "completed",
    started_at: datetime | None = None,
    transcript: list[DebateTurn] | None = None,
) -> DebateState:
    s = DebateState(
        id=new_debate_id(),
        agents=["claude", "codex"],
        topic="topic",
        persona="default",
        max_turns=5,
        history_window=3,
        terminator_spec="any",
        timeout_seconds_per_turn=60.0,
        started_at=started_at or datetime(2026, 5, 3, 12, 0, tzinfo=timezone.utc),
        state=state,
    )
    if state in ("completed", "cancelled", "error"):
        s.finished_at = datetime(2026, 5, 3, 12, 5, tzinfo=timezone.utc)
        s.terminated_by = "max_turns"
    s.transcript = transcript or []
    return s


# ---- schema ----

def test_schema_creates_tables(fresh_archive: Archive) -> None:
    """Schema initialised on first save; both tables exist."""
    fresh_archive._save_sync(_make_state())
    with sqlite3.connect(fresh_archive.db_path) as conn:
        tables = {row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )}
    assert "debates" in tables
    assert "schema_version" in tables


def test_schema_version_seeded(fresh_archive: Archive) -> None:
    fresh_archive._save_sync(_make_state())
    with sqlite3.connect(fresh_archive.db_path) as conn:
        v = conn.execute("SELECT version FROM schema_version").fetchone()
    assert v[0] == SCHEMA_VERSION


# ---- save / load roundtrip ----

async def test_save_and_load_roundtrip(fresh_archive: Archive) -> None:
    s = _make_state(transcript=[
        DebateTurn(0, "claude", 0, "first", 1.0, True),
        DebateTurn(1, "codex", 1, "second", 2.5, True),
    ])
    await fresh_archive.save(s)
    loaded = await fresh_archive.load(s.id)
    assert loaded is not None
    assert loaded.id == s.id
    assert loaded.state == "completed"
    assert loaded.terminated_by == "max_turns"
    assert len(loaded.transcript) == 2
    assert loaded.transcript[0].response == "first"
    assert loaded.transcript[1].duration_seconds == 2.5


async def test_load_unknown_returns_none(fresh_archive: Archive) -> None:
    assert (await fresh_archive.load("nonexistent")) is None


async def test_save_idempotent(fresh_archive: Archive) -> None:
    """Re-saving the same id replaces (INSERT OR REPLACE)."""
    s = _make_state()
    await fresh_archive.save(s)
    s.terminated_by = "done"
    await fresh_archive.save(s)
    loaded = await fresh_archive.load(s.id)
    assert loaded.terminated_by == "done"


async def test_save_dict_terminator_spec_roundtrips(fresh_archive: Archive) -> None:
    """terminator_spec as JSON dict survives save/load."""
    s = _make_state()
    s.terminator_spec = {"and": ["max_turns", "done"]}
    await fresh_archive.save(s)
    loaded = await fresh_archive.load(s.id)
    assert loaded.terminator_spec == {"and": ["max_turns", "done"]}


# ---- list ----

async def test_list_orders_by_started_at_desc(fresh_archive: Archive) -> None:
    older = _make_state(started_at=datetime(2026, 5, 1, tzinfo=timezone.utc))
    newer = _make_state(started_at=datetime(2026, 5, 3, tzinfo=timezone.utc))
    middle = _make_state(started_at=datetime(2026, 5, 2, tzinfo=timezone.utc))
    for s in (older, newer, middle):
        await fresh_archive.save(s)
    rows = await fresh_archive.list()
    ids = [r["debate_id"] for r in rows]
    assert ids == [newer.id, middle.id, older.id]


async def test_list_summary_excludes_transcript(fresh_archive: Archive) -> None:
    s = _make_state(transcript=[DebateTurn(0, "x", 0, "huge", 0.1, True)])
    await fresh_archive.save(s)
    rows = await fresh_archive.list()
    assert "transcript" not in rows[0]
    assert "transcript_json" not in rows[0]
    # But essential summary fields are present.
    assert rows[0]["debate_id"] == s.id
    assert rows[0]["state"] == s.state


async def test_list_clamps_limit(fresh_archive: Archive) -> None:
    """limit < 1 → 1; limit > 100 → 100."""
    for _ in range(3):
        await fresh_archive.save(_make_state())
    assert len(await fresh_archive.list(limit=0)) == 1
    assert len(await fresh_archive.list(limit=999)) == 3  # only 3 saved


# ---- delete ----

async def test_delete_removes_row(fresh_archive: Archive) -> None:
    s = _make_state()
    await fresh_archive.save(s)
    assert (await fresh_archive.load(s.id)) is not None
    deleted = await fresh_archive.delete(s.id)
    assert deleted is True
    assert (await fresh_archive.load(s.id)) is None


async def test_delete_nonexistent_returns_false(fresh_archive: Archive) -> None:
    deleted = await fresh_archive.delete("ghost")
    assert deleted is False


# ---- module-level wrappers ----

async def test_module_level_wrappers_work(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """archive_save/load/list/delete go through the singleton."""
    db_path = tmp_path / "wrappers.db"
    monkeypatch.setattr(Archive, "_instance", None)
    Archive.get(db_path)  # initialise singleton with our path

    s = _make_state()
    await archive_save(s)
    loaded = await archive_load(s.id)
    assert loaded is not None
    rows = await archive_list()
    assert any(r["debate_id"] == s.id for r in rows)
    assert (await archive_delete(s.id)) is True


# ---- parent dir auto-create ----

async def test_save_creates_parent_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """If ~/.consult-mcp/ doesn't exist, save creates it."""
    nested = tmp_path / "nested" / "deeper" / "archive.db"
    assert not nested.parent.exists()
    monkeypatch.setattr(Archive, "_instance", None)
    arch = Archive.get(nested)
    await arch.save(_make_state())
    assert nested.exists()
    assert nested.parent.is_dir()
