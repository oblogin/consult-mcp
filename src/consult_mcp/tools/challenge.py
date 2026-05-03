"""``challenge`` MCP tool — anti-sycophancy single-agent pushback.

Pattern from Zen MCP Server: explicit "don't reflexively agree" wrapper. Cheaper than
re-prompting via ``consult`` because the persona is hardcoded and the prompt frames
the input as a claim to push back on.
"""

from __future__ import annotations

import logging

from consult_mcp import server as _server
from consult_mcp.tools._common import run_with_persona

log = logging.getLogger("consult_mcp.tools.challenge")

# Hardcoded persona — challenge loses its meaning if the caller can override it.
_CHALLENGE_PERSONA = "skeptic"


@_server.mcp.tool()
async def challenge(
    agent: str,
    claim: str,
    timeout_seconds: float | None = None,
) -> dict:
    """Push back on a claim — agent with skeptic persona finds counter-arguments.

    Use cases:
      - Anti-sycophancy: counterweight to consultations that always seem to agree
      - Sanity-check a design before committing to it
      - Surface failure modes you might have missed

    The persona is fixed to ``skeptic``; passing a different persona is not allowed
    (would defeat the tool's purpose).
    """
    if _server._AGENTS is None or _server._PERSONAS is None:
        return {
            "status": "error",
            "error": {
                "type": "server_not_initialized",
                "message": "Agent/persona registries not loaded.",
            },
        }

    if not claim.strip():
        return {
            "status": "error",
            "error": {"type": "empty_input", "message": "claim required"},
        }

    # Sanity: ensure the skeptic persona is registered (startup invariant).
    if _CHALLENGE_PERSONA not in _server._PERSONAS.names():
        return {
            "status": "error",
            "error": {
                "type": "missing_persona",
                "message": (
                    f"Persona {_CHALLENGE_PERSONA!r} not registered. Reinstall consult-mcp "
                    "or check ~/.consult-mcp/personas/ for an override that broke startup."
                ),
            },
        }

    log.info("challenge: agent=%s claim_len=%d", agent, len(claim))

    prompt = (
        "## Claim\n"
        f"{claim}\n\n"
        "## Task\nPush back on this claim. Find weaknesses, edge cases, and "
        "counter-arguments. Don't reflexively agree."
    )
    return await run_with_persona(
        agent_name=agent,
        prompt=prompt,
        persona_name=_CHALLENGE_PERSONA,
        timeout=timeout_seconds,
    )
