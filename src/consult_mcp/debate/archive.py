"""SQLite archive for completed debates (IT-003/E-01 + E-02).

Schema is denormalized — one row per debate with the transcript stored as JSON.
Active debates live in ``DebateStore`` (memory only); archive is written by the loop's
finally block once a debate reaches a terminal state.

The module exposes ``archive_save`` / ``archive_load`` / ``archive_list`` /
``archive_delete`` as module-level functions backed by a singleton ``Archive`` so the
round-robin loop can call them without dependency injection.
"""

from __future__ import annotations

import asyncio
import json
import logging
import sqlite3
from pathlib import Path

from consult_mcp.debate.state import DebateState

log = logging.getLogger("consult_mcp.debate.archive")

SCHEMA_VERSION = 1
DEFAULT_DB_PATH = Path.home() / ".consult-mcp" / "archive.db"

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL);
INSERT OR IGNORE INTO schema_version (version) VALUES (1);

CREATE TABLE IF NOT EXISTS debates (
    debate_id TEXT PRIMARY KEY,
    state TEXT NOT NULL,
    agents TEXT NOT NULL,
    topic TEXT NOT NULL,
    persona TEXT NOT NULL,
    max_turns INTEGER NOT NULL,
    history_window INTEGER NOT NULL,
    terminator_spec TEXT NOT NULL,
    timeout_seconds_per_turn REAL NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    terminated_by TEXT,
    error_message TEXT,
    transcript_json TEXT NOT NULL,
    rotation_cursor INTEGER NOT NULL,
    slot_down_json TEXT NOT NULL,
    cancel_generation_at_start INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_debates_started_at ON debates(started_at DESC);
CREATE INDEX IF NOT EXISTS idx_debates_state ON debates(state);
"""


class Archive:
    """SQLite-backed persistence for finished debates."""

    _instance: Archive | None = None

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = Path(db_path) if db_path else DEFAULT_DB_PATH

    @classmethod
    def get(cls, db_path: Path | None = None) -> Archive:
        """Singleton; pass ``db_path`` only on first call (or in tests)."""
        if cls._instance is None or db_path is not None:
            cls._instance = cls(db_path)
        return cls._instance

    def _connect(self) -> sqlite3.Connection:
        """Open a connection, ensuring parent dir + schema exist."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.executescript(_SCHEMA_SQL)
        return conn

    # ---- sync inner methods ----

    def _save_sync(self, state: DebateState) -> None:
        d = state.to_archive_dict()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO debates (
                    debate_id, state, agents, topic, persona, max_turns,
                    history_window, terminator_spec, timeout_seconds_per_turn,
                    started_at, finished_at, terminated_by, error_message,
                    transcript_json, rotation_cursor, slot_down_json,
                    cancel_generation_at_start
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    d["id"],
                    d["state"],
                    json.dumps(d["agents"]),
                    d["topic"],
                    d["persona"],
                    d["max_turns"],
                    d["history_window"],
                    json.dumps(d["terminator_spec"]),
                    d["timeout_seconds_per_turn"],
                    d["started_at"],
                    d["finished_at"],
                    d["terminated_by"],
                    d["error_message"],
                    json.dumps(d["transcript"]),
                    d["rotation_cursor"],
                    json.dumps(d["slot_down"]),
                    d["cancel_generation_at_start"],
                ),
            )
            conn.commit()

    def _load_sync(self, debate_id: str) -> DebateState | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM debates WHERE debate_id = ?", (debate_id,)
            ).fetchone()
        if row is None:
            return None
        return DebateState.from_archive_dict({
            "id": row["debate_id"],
            "agents": json.loads(row["agents"]),
            "topic": row["topic"],
            "persona": row["persona"],
            "max_turns": row["max_turns"],
            "history_window": row["history_window"],
            "terminator_spec": json.loads(row["terminator_spec"]),
            "timeout_seconds_per_turn": row["timeout_seconds_per_turn"],
            "started_at": row["started_at"],
            "finished_at": row["finished_at"],
            "state": row["state"],
            "terminated_by": row["terminated_by"],
            "error_message": row["error_message"],
            "transcript": json.loads(row["transcript_json"]),
            "rotation_cursor": row["rotation_cursor"],
            "slot_down": json.loads(row["slot_down_json"]),
            "cancel_generation_at_start": row["cancel_generation_at_start"],
        })

    def _list_sync(self, *, limit: int = 20) -> list[dict]:
        limit = max(1, min(int(limit), 100))
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT debate_id, state, agents, topic, started_at, finished_at,
                       terminated_by
                FROM debates
                ORDER BY started_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            {
                "debate_id": r["debate_id"],
                "state": r["state"],
                "agents": json.loads(r["agents"]),
                "topic": r["topic"],
                "started_at": r["started_at"],
                "finished_at": r["finished_at"],
                "terminated_by": r["terminated_by"],
            }
            for r in rows
        ]

    def _delete_sync(self, debate_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM debates WHERE debate_id = ?", (debate_id,))
            conn.commit()
            return cur.rowcount > 0

    # ---- async public API ----

    async def save(self, state: DebateState) -> None:
        await asyncio.to_thread(self._save_sync, state)

    async def load(self, debate_id: str) -> DebateState | None:
        return await asyncio.to_thread(self._load_sync, debate_id)

    async def list(self, *, limit: int = 20) -> list[dict]:
        return await asyncio.to_thread(self._list_sync, limit=limit)

    async def delete(self, debate_id: str) -> bool:
        return await asyncio.to_thread(self._delete_sync, debate_id)


# ---- module-level convenience wrappers used by loop.py / debate tools ----


async def archive_save(state: DebateState) -> None:
    await Archive.get().save(state)


async def archive_load(debate_id: str) -> DebateState | None:
    return await Archive.get().load(debate_id)


async def archive_list(*, limit: int = 20) -> list[dict]:
    return await Archive.get().list(limit=limit)


async def archive_delete(debate_id: str) -> bool:
    return await Archive.get().delete(debate_id)
