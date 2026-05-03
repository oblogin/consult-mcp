"""``debate_replay`` MCP tool — full transcript replay (IT-003/D-04).

Memory wins on id collision; falls back to SQLite archive for finished debates.
Returns the same shape as ``debate_status``.
"""

from __future__ import annotations

from consult_mcp import server as _server
from consult_mcp.debate.archive import archive_load
from consult_mcp.debate.state import DebateStore
from consult_mcp.tools.debate_status import serialize_state


@_server.mcp.tool()
async def debate_replay(debate_id: str) -> dict:
    """Return full transcript for a debate (memory first, then archive)."""
    state = await DebateStore.get().get_by_id(debate_id)
    if state is None:
        state = await archive_load(debate_id)
    if state is None:
        return {
            "status": "error",
            "error": {
                "type": "not_found",
                "message": f"no debate with id {debate_id!r} in memory or archive",
            },
        }
    return serialize_state(state)
