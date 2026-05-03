"""``consult_parallel`` MCP tool — fan-out the same prompt to N agents in parallel."""

from __future__ import annotations

import logging
import time

from consult_mcp import server as _server
from consult_mcp.tools._common import overall_status, parallel_summary, run_parallel

log = logging.getLogger("consult_mcp.tools.consult_parallel")


@_server.mcp.tool()
async def consult_parallel(
    agents: list[str],
    prompt: str,
    persona: str = "default",
    timeout_seconds: float | None = None,
) -> dict:
    """Fan-out the same prompt to multiple CLI agents in parallel.

    Use cases:
      - Cross-validate: ask claude, codex, and gemini the same question
      - Variant generation: pass ["claude", "claude"] for two independent responses
      - Collect diverse perspectives on a design or claim

    Wall time = max(per-agent latency), not sum. Duplicates are NOT deduplicated —
    each entry runs independently (intentional, supports variant generation).
    """
    if _server._AGENTS is None or _server._PERSONAS is None:
        return {
            "status": "error",
            "error": {
                "type": "server_not_initialized",
                "message": "Agent/persona registries not loaded.",
            },
        }

    if not agents:
        return {
            "status": "error",
            "error": {"type": "empty_agents", "message": "agents[] must not be empty"},
        }

    log.info("consult_parallel: agents=%s persona=%s prompt_len=%d", agents, persona, len(prompt))

    start = time.monotonic()
    results = await run_parallel(agents, prompt, persona, timeout_seconds)
    wall = time.monotonic() - start

    return {
        "status": overall_status(results),
        "responses": results,
        "summary": parallel_summary(results, wall),
    }
