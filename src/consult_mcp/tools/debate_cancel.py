"""``debate_cancel`` MCP tool — request cancellation of a running debate (IT-003/D-03).

Cancellation is **soft**: bumps the per-id generation counter, the loop sees it
between turns and exits with ``terminated_by="cancel"``. Best-effort — if the loop
is mid-CLI-invocation, cancellation lands when that turn returns.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from consult_mcp import server as _server
from consult_mcp.debate.state import CancellationRegistry, DebateStore

log = logging.getLogger("consult_mcp.tools.debate_cancel")


@_server.mcp.tool()
async def debate_cancel(debate_id: str) -> dict:
    """Request cancellation of a running debate. Returns immediately.

    If the debate is already finished (completed / cancelled / error), this is a
    no-op and returns ``already_finished=true``. The loop polls the cancellation
    flag between turns, so cancellation may take up to one turn-latency to land.
    """
    state = await DebateStore.get().get_by_id(debate_id)
    if state is None:
        return {
            "status": "error",
            "error": {
                "type": "not_found",
                "message": f"no debate with id {debate_id!r} in memory",
            },
        }

    if state.state in ("completed", "cancelled", "error"):
        log.info(
            "debate_cancel: id=%s already finished (state=%s)",
            debate_id, state.state,
        )
        return {
            "status": "success",
            "debate_id": debate_id,
            "already_finished": True,
            "final_state": state.state,
            "terminated_by": state.terminated_by,
        }

    log.info("debate_cancel: id=%s state_before=%s", debate_id, state.state)
    await CancellationRegistry.get().request_cancel(debate_id)

    return {
        "status": "success",
        "debate_id": debate_id,
        "already_finished": False,
        "requested_at": datetime.now(timezone.utc).isoformat(),
    }
