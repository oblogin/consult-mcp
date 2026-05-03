"""``apilookup`` MCP tool — fetch current docs for an API/library/SDK (IT-004/C-01).

Wraps ``run_with_persona`` with the ``researcher_current`` persona, which forces the
agent to look up this-year's documentation and cite sources. Default agent is
``gemini`` because Gemini CLI has web search available out of the box; other agents
fall back to training-data answers (and flag this in their response).
"""

from __future__ import annotations

import logging

from consult_mcp import server as _server
from consult_mcp.tools._common import run_with_persona

log = logging.getLogger("consult_mcp.tools.apilookup")

_PERSONA = "researcher_current"


@_server.mcp.tool()
async def apilookup(
    query: str,
    agent: str = "gemini",
    timeout_seconds: float | None = None,
) -> dict:
    """Look up current documentation for an API/library/SDK using web-capable CLI.

    Use cases:
      - Verify an SDK's current version + breaking changes before upgrading
      - Find the canonical doc URL for a feature you only half-remember
      - Spot deprecations introduced in the last 12 months

    Default agent is ``gemini`` (web search built in via the headless CLI). Other
    agents will answer from training data and flag the staleness in their response.
    """
    if _server._AGENTS is None or _server._PERSONAS is None:
        return _err("server_not_initialized", "Agent/persona registries not loaded.")

    if not query.strip():
        return _err("empty_query", "query required")

    if agent not in _server._AGENTS.names():
        return _err(
            "unknown_agent",
            f"Unknown agent {agent!r}. Available: {_server._AGENTS.names()}",
        )

    if _PERSONA not in _server._PERSONAS.names():
        return _err(
            "missing_persona",
            f"Persona {_PERSONA!r} not registered — packaging broken or override "
            "removed it. Reinstall or check ~/.consult-mcp/personas/.",
        )

    log.info("apilookup: agent=%s query_len=%d", agent, len(query))
    prompt = (
        "# API/SDK Lookup\n\n"
        f"Query: {query.strip()}\n\n"
        "Provide CURRENT (this year's) information. Cite sources with URLs and dates. "
        "If you can only find information older than 1 year, flag that explicitly."
    )
    return await run_with_persona(
        agent_name=agent,
        prompt=prompt,
        persona_name=_PERSONA,
        timeout=timeout_seconds,
    )


def _err(type_: str, message: str) -> dict:
    return {"status": "error", "error": {"type": type_, "message": message}}
