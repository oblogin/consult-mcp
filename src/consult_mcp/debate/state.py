"""DebateState — dataclass holding everything about an in-flight or finished debate.

Designed to round-trip through ``to_archive_dict()`` / ``from_archive_dict()`` for
SQLite persistence. The ``task_handle`` (asyncio.Task) is intentionally non-serializable
and reset to None on rehydration.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

log = logging.getLogger("consult_mcp.debate.state")

DEBATE_STATES = ("pending", "running", "completed", "cancelled", "error")
TERMINATED_BY_VALUES = ("max_turns", "done", "cancel", "all_slots_down", "error", "stale")


def new_debate_id() -> str:
    """UUID4 hex string used as the debate's primary key."""
    return uuid.uuid4().hex


@dataclass
class DebateTurn:
    """One round-robin turn record."""

    index: int           # 0-based turn number
    role: str            # speaker agent name (e.g. "claude")
    speaker_idx: int     # index into DebateState.agents
    response: str        # full agent response text (empty if turn failed)
    duration_seconds: float
    succeeded: bool
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "role": self.role,
            "speaker_idx": self.speaker_idx,
            "response": self.response,
            "duration_seconds": self.duration_seconds,
            "succeeded": self.succeeded,
            "error": self.error,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> DebateTurn:
        return cls(
            index=int(d["index"]),
            role=str(d["role"]),
            speaker_idx=int(d["speaker_idx"]),
            response=str(d.get("response", "")),
            duration_seconds=float(d.get("duration_seconds", 0.0)),
            succeeded=bool(d.get("succeeded", False)),
            error=d.get("error"),
        )


@dataclass
class DebateState:
    """All state associated with one debate.

    Lifecycle: pending → running → (completed | cancelled | error).
    `terminated_by` records the reason for the terminal transition.
    `task_handle` is the asyncio.Task running the round-robin loop; it's kept here
    so external cancellation can poke it. Not serialized for archive.
    """

    id: str
    agents: list[str]
    topic: str
    persona: str
    max_turns: int
    history_window: int
    terminator_spec: str | dict[str, Any]
    timeout_seconds_per_turn: float

    started_at: datetime
    state: str = "pending"
    finished_at: datetime | None = None
    terminated_by: str | None = None
    error_message: str | None = None

    transcript: list[DebateTurn] = field(default_factory=list)
    rotation_cursor: int = 0
    slot_down: list[bool] = field(default_factory=list)
    cancel_generation_at_start: int = 0

    # Runtime-only, not serialized.
    task_handle: Any = field(default=None, repr=False)
    # Cached parsed terminator tree (populated by loop, not serialized).
    terminator: Any = field(default=None, repr=False)

    def __post_init__(self) -> None:
        if self.state not in DEBATE_STATES:
            raise ValueError(f"invalid state {self.state!r}")
        if self.terminated_by is not None and self.terminated_by not in TERMINATED_BY_VALUES:
            raise ValueError(f"invalid terminated_by {self.terminated_by!r}")
        # Initialise per-slot down flags if caller didn't.
        if not self.slot_down:
            self.slot_down = [False] * len(self.agents)
        elif len(self.slot_down) != len(self.agents):
            raise ValueError("slot_down length must match agents")

    # ---- archive serialization ----

    def to_archive_dict(self) -> dict[str, Any]:
        """JSON-serializable snapshot for SQLite persistence (E-02).

        Excludes ``task_handle`` and the parsed ``terminator`` tree. ``terminator_spec``
        is preserved verbatim so the spec can be re-parsed on rehydration.
        """
        return {
            "id": self.id,
            "agents": list(self.agents),
            "topic": self.topic,
            "persona": self.persona,
            "max_turns": self.max_turns,
            "history_window": self.history_window,
            "terminator_spec": self.terminator_spec,
            "timeout_seconds_per_turn": self.timeout_seconds_per_turn,
            "started_at": self.started_at.isoformat(),
            "finished_at": self.finished_at.isoformat() if self.finished_at else None,
            "state": self.state,
            "terminated_by": self.terminated_by,
            "error_message": self.error_message,
            "transcript": [t.to_dict() for t in self.transcript],
            "rotation_cursor": self.rotation_cursor,
            "slot_down": list(self.slot_down),
            "cancel_generation_at_start": self.cancel_generation_at_start,
        }

    @classmethod
    def from_archive_dict(cls, d: dict[str, Any]) -> DebateState:
        """Inverse of ``to_archive_dict``. ``task_handle`` and ``terminator`` start None."""
        started_at = _parse_iso(d["started_at"])
        finished_raw = d.get("finished_at")
        finished_at = _parse_iso(finished_raw) if finished_raw else None
        return cls(
            id=str(d["id"]),
            agents=list(d["agents"]),
            topic=str(d["topic"]),
            persona=str(d["persona"]),
            max_turns=int(d["max_turns"]),
            history_window=int(d["history_window"]),
            terminator_spec=d["terminator_spec"],
            timeout_seconds_per_turn=float(d["timeout_seconds_per_turn"]),
            started_at=started_at,
            state=str(d.get("state", "pending")),
            finished_at=finished_at,
            terminated_by=d.get("terminated_by"),
            error_message=d.get("error_message"),
            transcript=[DebateTurn.from_dict(t) for t in d.get("transcript", [])],
            rotation_cursor=int(d.get("rotation_cursor", 0)),
            slot_down=list(d.get("slot_down", [False] * len(d["agents"]))),
            cancel_generation_at_start=int(d.get("cancel_generation_at_start", 0)),
        )


def _parse_iso(s: str) -> datetime:
    """Parse ISO-8601 timestamp from archive. Tolerant of trailing 'Z'."""
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    return datetime.fromisoformat(s)


# ---------------------------------------------------------------------------
# Singleton store of in-flight + recently-finished debates.
# ---------------------------------------------------------------------------


class DebateStore:
    """Singleton dict-like store of ``DebateState`` objects keyed by debate id.

    All access is serialised via ``asyncio.Lock`` so concurrent ``debate_start`` /
    ``debate_status`` / ``debate_cancel`` invocations don't race.
    """

    _instance: DebateStore | None = None

    def __init__(self) -> None:
        self._debates: dict[str, DebateState] = {}
        self._lock = asyncio.Lock()

    @classmethod
    def get(cls) -> DebateStore:
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    async def add(self, state: DebateState) -> None:
        async with self._lock:
            if state.id in self._debates:
                raise ValueError(f"debate {state.id!r} already in store")
            self._debates[state.id] = state

    async def get_by_id(self, id: str) -> DebateState | None:
        async with self._lock:
            return self._debates.get(id)

    async def remove(self, id: str) -> None:
        """Remove a debate from memory. Idempotent. Releases its cancellation entry."""
        async with self._lock:
            self._debates.pop(id, None)
        # Cleanup cancellation generation counter (decision #8 from review).
        CancellationRegistry.get().release(id)

    async def all(self, *, active_only: bool = False) -> list[DebateState]:
        async with self._lock:
            items = list(self._debates.values())
        if active_only:
            return [s for s in items if s.state in ("pending", "running")]
        return items

    async def cleanup_stale(self, max_age_seconds: float = 3600.0) -> int:
        """Mark debates older than ``max_age_seconds`` and still running as stale errors.

        Doesn't kill the asyncio task — it will see the cancellation flag on next
        iteration. Returns the number of debates affected.
        """
        cutoff = datetime.now(timezone.utc) - timedelta(seconds=max_age_seconds)
        affected = 0
        async with self._lock:
            for state in self._debates.values():
                if state.state != "running":
                    continue
                started = _ensure_aware(state.started_at)
                if started < cutoff:
                    state.state = "error"
                    state.terminated_by = "stale"
                    state.error_message = (
                        f"debate exceeded {max_age_seconds:.0f}s wall-clock; marked stale"
                    )
                    state.finished_at = datetime.now(timezone.utc)
                    affected += 1
        return affected


def _ensure_aware(dt: datetime) -> datetime:
    """Treat naive datetimes as UTC for stale comparisons."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


# ---------------------------------------------------------------------------
# Per-debate cancellation generation counter.
# ---------------------------------------------------------------------------


class CancellationRegistry:
    """Per-id cancellation generation counter.

    External callers ``request_cancel(id)`` to bump the counter; the round-robin loop
    snapshots it at start and polls ``is_cancelled_since(snapshot)`` between turns. A
    counter that has advanced past the snapshot means cancel was requested AFTER the
    debate started — the loop aborts. ``release(id)`` removes the entry once the debate
    is fully done so the dict doesn't grow unbounded over server uptime.
    """

    _instance: CancellationRegistry | None = None

    def __init__(self) -> None:
        self._generations: dict[str, int] = {}
        self._lock = asyncio.Lock()

    @classmethod
    def get(cls) -> CancellationRegistry:
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def snapshot(self, id: str) -> int:
        """Return current counter for id, initialising to 0 if missing.

        Called at debate-loop start; the returned value is the watermark.
        """
        # Synchronous on purpose — called from the loop's hot path.
        return self._generations.setdefault(id, 0)

    async def request_cancel(self, id: str) -> None:
        """Atomically bump the counter for id by 1."""
        async with self._lock:
            self._generations[id] = self._generations.get(id, 0) + 1

    def is_cancelled_since(self, id: str, snapshot: int) -> bool:
        """True iff the counter has advanced past ``snapshot`` for this id."""
        return self._generations.get(id, 0) > snapshot

    def release(self, id: str) -> None:
        """Remove the entry. Idempotent. Prevents memory leak from finished debates."""
        self._generations.pop(id, None)
