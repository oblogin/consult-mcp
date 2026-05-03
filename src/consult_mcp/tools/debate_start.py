"""``debate_start`` MCP tool — kick off an async round-robin debate (IT-003/D-01).

Returns ``debate_id`` synchronously; the round-robin loop runs in the background
as an ``asyncio.Task`` and updates the ``DebateState`` in ``DebateStore`` live.
Poll progress via ``debate_status``.
"""

from __future__ import annotations

import asyncio
import logging
import os
from datetime import datetime, timezone

from consult_mcp import server as _server
from consult_mcp.debate.loop import run_debate_loop
from consult_mcp.debate.state import (
    CancellationRegistry,
    DebateState,
    DebateStore,
    new_debate_id,
)
from consult_mcp.debate.terminator import parse_terminator

log = logging.getLogger("consult_mcp.tools.debate_start")

DEFAULT_MAX_ACTIVE_DEBATES = 5


def _max_active_debates() -> int:
    """Resource-limit knob (decision #10 from IT-003 review)."""
    raw = os.getenv("CONSULT_MCP_MAX_ACTIVE_DEBATES")
    if not raw:
        return DEFAULT_MAX_ACTIVE_DEBATES
    try:
        n = int(raw)
        return max(1, n)
    except ValueError:
        return DEFAULT_MAX_ACTIVE_DEBATES


@_server.mcp.tool()
async def debate_start(
    agents: list[str],
    topic: str,
    max_turns: int = 10,
    history_window: int = 6,
    persona: str = "default",
    terminator: str | dict = "any",
    timeout_seconds_per_turn: float = 120.0,
) -> dict:
    """Start an async round-robin debate. Returns ``debate_id`` immediately.

    The loop runs in the background; poll ``debate_status(debate_id)`` for progress
    and final transcript. Use ``debate_cancel(debate_id)`` to abort early.

    Use cases:
      - Long deliberation between 2-6 agents (each round ≈ per-agent latency)
      - When you want to step away and check back later
      - Need a transcript saved for replay (auto-archived in SQLite on completion)
    """
    if _server._AGENTS is None or _server._PERSONAS is None:
        return _err("server_not_initialized", "Agent/persona registries not loaded.")

    # ---- validation ----
    if not isinstance(agents, list) or not (2 <= len(agents) <= 6):
        return _err(
            "invalid_agents_count",
            f"agents must be a list of 2-6 names; got {len(agents) if isinstance(agents, list) else type(agents).__name__}",
        )
    available = _server._AGENTS.names()
    unknown = [a for a in agents if a not in available]
    if unknown:
        return _err(
            "unknown_agent",
            f"unknown agent(s) {unknown}; available: {available}",
        )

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

    # ---- build state + spawn loop ----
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
    state.task_handle = asyncio.create_task(run_debate_loop(state))

    log.info(
        "debate_start: id=%s agents=%s max_turns=%d terminator=%r",
        debate_id, agents, max_turns, terminator,
    )

    return {
        "status": "success",
        "debate_id": debate_id,
        "started_at": state.started_at.isoformat(),
        "agents": list(agents),
        "topic": state.topic,
        "max_turns": max_turns,
        "history_window": history_window,
        "terminator": terminator,
    }


def _err(type_: str, message: str) -> dict:
    return {"status": "error", "error": {"type": type_, "message": message}}
