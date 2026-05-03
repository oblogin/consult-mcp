"""``debate_status`` MCP tool — poll a debate's current state (IT-003/D-02).

Lookup order: in-memory store → SQLite archive → not_found error.
"""

from __future__ import annotations

import logging

from consult_mcp import server as _server
from consult_mcp.debate.archive import archive_load
from consult_mcp.debate.state import DebateState, DebateStore

log = logging.getLogger("consult_mcp.tools.debate_status")


def _serialize_state(state: DebateState) -> dict:
    """Project a DebateState into the response shape (transcript-inclusive)."""
    return {
        "status": "success",
        "debate_id": state.id,
        "state": state.state,
        "agents": list(state.agents),
        "topic": state.topic,
        "started_at": state.started_at.isoformat(),
        "finished_at": state.finished_at.isoformat() if state.finished_at else None,
        "terminated_by": state.terminated_by,
        "turn_count": len(state.transcript),
        "transcript": [t.to_dict() for t in state.transcript],
        "error_message": state.error_message,
    }


@_server.mcp.tool()
async def debate_status(debate_id: str) -> dict:
    """Get current status of a debate (pending/running/completed/cancelled/error)."""
    state = await DebateStore.get().get_by_id(debate_id)
    if state is None:
        archived = await archive_load(debate_id)
        if archived is None:
            return {
                "status": "error",
                "error": {
                    "type": "not_found",
                    "message": f"no debate with id {debate_id!r} in memory or archive",
                },
            }
        state = archived

    log.debug(
        "debate_status: id=%s state=%s turn_count=%d",
        state.id, state.state, len(state.transcript),
    )
    return _serialize_state(state)


# Re-exposed for D-04 (debate_replay).
serialize_state = _serialize_state
