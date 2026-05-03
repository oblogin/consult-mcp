"""``debate_list`` MCP tool — list active and archived debates (IT-003/D-04)."""

from __future__ import annotations

from consult_mcp import server as _server
from consult_mcp.debate.archive import archive_list
from consult_mcp.debate.state import DebateStore


@_server.mcp.tool()
async def debate_list(active_only: bool = False, limit: int = 20) -> dict:
    """List debates, sorted by ``started_at`` desc.

    With ``active_only=True``: only in-memory debates in pending/running state.
    Otherwise: merge in-memory + archive (memory wins on id collision), then sort.
    """
    limit = max(1, min(int(limit), 100))

    store = DebateStore.get()
    in_memory = await store.all(active_only=active_only)
    memory_summaries = [
        {
            "debate_id": s.id,
            "state": s.state,
            "agents": list(s.agents),
            "topic": s.topic,
            "started_at": s.started_at.isoformat(),
            "finished_at": s.finished_at.isoformat() if s.finished_at else None,
            "turn_count": len(s.transcript),
            "terminated_by": s.terminated_by,
        }
        for s in in_memory
    ]
    memory_ids = {s["debate_id"] for s in memory_summaries}

    if active_only:
        memory_summaries.sort(key=lambda r: r["started_at"], reverse=True)
        return {
            "status": "success",
            "debates": memory_summaries[:limit],
            "total": len(memory_summaries),
            "active": len(memory_summaries),
        }

    archived = await archive_list(limit=100)
    archive_summaries = [
        {**a, "turn_count": None}  # archive list omits turn_count to save bytes
        for a in archived
        if a["debate_id"] not in memory_ids
    ]

    merged = memory_summaries + archive_summaries
    merged.sort(key=lambda r: r["started_at"], reverse=True)
    active_count = sum(1 for s in memory_summaries if s["state"] in ("pending", "running"))

    return {
        "status": "success",
        "debates": merged[:limit],
        "total": len(merged),
        "active": active_count,
    }
