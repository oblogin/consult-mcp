"""Normalisation layer between ``DebateState`` (live/archived) and the public
``ExportPayload`` schema consumed by ``debate_export``.

Why this layer exists: the in-memory ``DebateState`` (`state.py`) and archive rows
(`archive.py`) may diverge — legacy archived debates can lack fields such as
``duration_seconds`` or ``error_message``. Live and archived sources also need
identical projection so the export tool produces stable output regardless of
``source``. All defaulting / coercion happens here so the tool itself stays simple.

The schema this module produces is **stable**: it is versioned via
``ExportPayload.schema_version`` (currently ``1``). Future breaking changes bump
the version; consumers may pin to a version.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from consult_mcp.debate.state import DebateState

EXPORT_SCHEMA_VERSION = 1

Source = Literal["memory", "archive"]


@dataclass(frozen=True)
class ExportTurn:
    """One turn projected for export."""

    n: int                                # 1-based for display
    agent: str
    duration_seconds: float | None
    status: Literal["success", "error"]
    body: str
    error_message: str | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "n": self.n,
            "agent": self.agent,
            "duration_seconds": self.duration_seconds,
            "status": self.status,
            "body": self.body,
            "error_message": self.error_message,
        }


@dataclass(frozen=True)
class DebateExportState:
    """Stable export-shape projection of a ``DebateState``."""

    schema_version: int
    debate_id: str
    state: str                            # pending | running | completed | cancelled | error
    started_at: str                       # iso8601
    finished_at: str | None
    agents: list[str]
    max_turns: int
    terminated_by: str | None
    turn_count: int
    topic: str
    turns: list[ExportTurn]
    source: Source

    @classmethod
    def from_state(cls, state: DebateState, source: Source) -> DebateExportState:
        """Project ``DebateState`` into the export shape with safe defaults.

        Missing/legacy fields collapse to ``None``; turn ``status`` is derived from
        ``succeeded`` so the output schema is consistent regardless of writer.
        """
        turns: list[ExportTurn] = []
        for i, t in enumerate(state.transcript, start=1):
            # `t` may be DebateTurn or a dict (legacy paths). Normalise via getattr/get.
            # Use the positional counter as the fallback for missing index — legacy
            # rows without `index` would otherwise all collide on n=1.
            index_raw = _get(t, "index", None)
            n = int(index_raw) + 1 if isinstance(index_raw, int) else i
            role = _get(t, "role", "?")
            response = _get(t, "response", "") or ""
            duration = _get(t, "duration_seconds", None)
            error = _get(t, "error", None)
            # If `error` is truthy, force status="error" regardless of the
            # `succeeded` field — legacy rows with missing `succeeded` would
            # otherwise default to True and produce inconsistent shape.
            succeeded = _get(t, "succeeded", True)
            status: Literal["success", "error"] = (
                "error" if error else ("success" if succeeded else "error")
            )
            turns.append(
                ExportTurn(
                    n=n,
                    agent=str(role),
                    duration_seconds=float(duration) if duration is not None else None,
                    status=status,
                    body=str(response),
                    error_message=str(error) if error else None,
                )
            )
        return cls(
            schema_version=EXPORT_SCHEMA_VERSION,
            debate_id=state.id,
            state=state.state,
            # Guard pending/legacy states where lifecycle didn't fill these.
            started_at=state.started_at.isoformat() if state.started_at else "",
            finished_at=state.finished_at.isoformat() if state.finished_at else None,
            agents=list(state.agents),
            max_turns=int(state.max_turns),
            terminated_by=state.terminated_by,
            turn_count=len(state.transcript),
            topic=str(state.topic),
            turns=turns,
            source=source,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "debate_id": self.debate_id,
            "state": self.state,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "agents": list(self.agents),
            "max_turns": self.max_turns,
            "terminated_by": self.terminated_by,
            "turn_count": self.turn_count,
            "topic": self.topic,
            "turns": [t.to_dict() for t in self.turns],
            "source": self.source,
        }


def _get(obj: Any, attr: str, default: Any) -> Any:
    """Read attribute from a dataclass or key from a dict; fall back to default."""
    if isinstance(obj, dict):
        return obj.get(attr, default)
    return getattr(obj, attr, default)
