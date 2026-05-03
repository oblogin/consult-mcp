"""``debate_run`` MCP tool — synchronous round-robin debate with progress (IT-008/B-01).

Sibling of ``debate_start``: same setup + loop, but the call **awaits the loop
to completion** and emits per-turn progress notifications via the FastMCP
``Context``. Returns the final state with the unified IT-008 return contract
(``success`` / ``cancelled`` / ``failed``).

Use cases:
- "I want to watch this debate live in my MCP client" — works in clients that
  honour ``progressToken`` (Claude Code does).
- Short debates (≤ client tool-call timeout) where polling is overhead.

For long debates that must outlive client reconnects, prefer ``debate_start`` +
``debate_status`` polling — ``debate_run`` is non-resumable by design.
"""

from __future__ import annotations

import asyncio
import logging
import os
from datetime import datetime, timezone
from typing import Any

from consult_mcp import server as _server
from consult_mcp.debate.loop import run_debate_loop
from consult_mcp.debate.state import (
    CancellationRegistry,
    DebateState,
    DebateStore,
    new_debate_id,
)
from consult_mcp.debate.terminator import parse_terminator
from consult_mcp.tools._streaming import ProgressBridge

log = logging.getLogger("consult_mcp.tools.debate_run")

DEFAULT_MAX_ACTIVE_DEBATES = 5


def _max_active_debates() -> int:
    raw = os.getenv("CONSULT_MCP_MAX_ACTIVE_DEBATES")
    if not raw:
        return DEFAULT_MAX_ACTIVE_DEBATES
    try:
        return max(1, int(raw))
    except ValueError:
        return DEFAULT_MAX_ACTIVE_DEBATES


@_server.mcp.tool()
async def debate_run(
    agents: list[str],
    topic: str,
    max_turns: int = 10,
    history_window: int = 6,
    persona: str = "default",
    terminator: str | dict = "any",
    timeout_seconds_per_turn: float = 120.0,
    ctx: Any | None = None,
) -> dict:
    """Run an async round-robin debate to completion, streaming progress.

    Same arguments as ``debate_start`` plus the FastMCP-injected ``ctx``. Returns
    when the loop terminates (max_turns / done / cancel / all_slots_down /
    error). Per-turn progress is emitted via ``ctx.report_progress`` if the
    client supports it (silently no-op otherwise).

    Return shape (IT-008/C-01 taxonomy):
      - ``status: "success"`` — debate completed normally
      - ``status: "cancelled"`` — external ``debate_cancel`` honoured between turns
      - ``status: "failed"`` — agent registry not initialised, all slots down,
        zero successful turns, or unhandled exception in the loop
    """
    if _server._AGENTS is None or _server._PERSONAS is None:
        return _err("server_not_initialized", "Agent/persona registries not loaded.")

    # ---- validation (mirrors debate_start) ----
    if not isinstance(agents, list) or not (2 <= len(agents) <= 6):
        return _err(
            "invalid_agents_count",
            f"agents must be a list of 2-6 names; got "
            f"{len(agents) if isinstance(agents, list) else type(agents).__name__}",
        )
    available = _server._AGENTS.names()
    unknown = [a for a in agents if a not in available]
    if unknown:
        return _err("unknown_agent", f"unknown agent(s) {unknown}; available: {available}")
    if not (2 <= max_turns <= 20):
        return _err("invalid_max_turns", f"max_turns must be 2-20; got {max_turns}")
    if not (2 <= history_window <= 20):
        return _err("invalid_history_window", f"history_window must be 2-20; got {history_window}")
    if not topic.strip():
        return _err("empty_input", "topic required")
    try:
        parse_terminator(terminator)
    except ValueError as exc:
        return _err("invalid_terminator", str(exc))

    # ---- resource limit ----
    store = DebateStore.get()
    actives = await store.all(active_only=True)
    limit = _max_active_debates()
    if len(actives) >= limit:
        return _err(
            "resource_limit",
            f"already {len(actives)} active debates (limit={limit}); "
            f"active ids: {[s.id for s in actives]}",
        )

    # ---- build state ----
    debate_id = new_debate_id()
    cancel_reg = CancellationRegistry.get()
    snapshot = cancel_reg.snapshot(debate_id)

    state = DebateState(
        id=debate_id,
        agents=list(agents),
        topic=topic.strip(),
        persona=persona,
        max_turns=max_turns,
        history_window=history_window,
        terminator_spec=terminator,
        timeout_seconds_per_turn=timeout_seconds_per_turn,
        started_at=datetime.now(timezone.utc),
        cancel_generation_at_start=snapshot,
    )
    await store.add(state)

    bridge = ProgressBridge(ctx)
    log.info(
        "debate_run: id=%s agents=%s max_turns=%d ctx=%s",
        debate_id, agents, max_turns, "yes" if ctx is not None else "no",
    )

    # ---- run loop in foreground; never raise out (except CancelledError, which
    # MUST propagate so FastMCP can clean up the closed stream and we don't
    # orphan the task or fool the runtime into thinking the call completed).
    state.task_handle = asyncio.create_task(
        run_debate_loop(state, progress_callback=bridge),
    )
    try:
        try:
            await state.task_handle
        except asyncio.CancelledError:
            log.info("debate_run: id=%s task cancelled by asyncio", debate_id)
            # Cancel the inner loop explicitly — awaiting a cancelled outer task
            # does NOT cancel the spawned task, so without this it keeps running.
            if not state.task_handle.done():
                state.task_handle.cancel()
            raise
        except Exception as exc:  # noqa: BLE001 — last-resort net
            log.exception("debate_run: id=%s unexpected loop error", debate_id)
            state.state = "error"
            if not state.error_message:
                state.error_message = f"unhandled error: {exc!r}"

        return _project_result(state)
    finally:
        # Release the cancellation registry entry so it doesn't leak across many
        # runs on a long-lived server. DebateStore.remove() also calls release(),
        # but debate_run doesn't remove the state (caller may still want to
        # inspect it via debate_status), so we release here directly.
        cancel_reg.release(debate_id)


def _project_result(state: DebateState) -> dict:
    """Map ``DebateState`` to the IT-008/C-01 return contract."""
    transcript = [t.to_dict() for t in state.transcript]
    base: dict[str, Any] = {
        "debate_id": state.id,
        "agents": list(state.agents),
        "topic": state.topic,
        "started_at": state.started_at.isoformat(),
        "finished_at": state.finished_at.isoformat() if state.finished_at else None,
        "terminated_by": state.terminated_by,
        "turn_count": len(state.transcript),
        "transcript": transcript,
    }

    if state.state == "completed":
        return {"status": "success", **base}

    if state.state == "cancelled":
        return {"status": "cancelled", "partial": True, **base}

    # state == "error" or "running" (shouldn't happen — task awaited) or "pending"
    # Surface a richer error message when the loop set terminated_by but no message.
    fallback_msg = (
        f"debate ended with state={state.state!r}, terminated_by={state.terminated_by!r}"
    )
    return {
        "status": "failed",
        "partial": True,
        "error": {
            "type": state.terminated_by or "loop_error",
            "message": state.error_message or fallback_msg,
        },
        **base,
    }


def _err(type_: str, message: str) -> dict:
    return {"status": "error", "error": {"type": type_, "message": message}}
