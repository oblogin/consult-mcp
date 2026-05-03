"""``consensus`` MCP tool — multi-agent verdict with optional stance steering.

Distinct from ``debate`` (IT-003): consensus is one-round-each + synthesized verdict,
optionally with assigned stances ("for"/"against"/"neutral") to force productive
disagreement. Pattern from Zen MCP Server.
"""

from __future__ import annotations

import logging
import time

from consult_mcp import server as _server
from consult_mcp.tools._common import (
    overall_status,
    parallel_summary,
    run_parallel_with_prompts,
    run_with_persona,
)

log = logging.getLogger("consult_mcp.tools.consensus")

VALID_STANCES = {"for", "against", "neutral"}

_STANCE_PREFIX = {
    "for": (
        "You are arguing FOR the proposition. Focus on supporting evidence, "
        "concrete benefits, and reasons it succeeds.\n\n"
    ),
    "against": (
        "You are arguing AGAINST the proposition. Focus on counter-evidence, "
        "specific risks, and ways it fails.\n\n"
    ),
    "neutral": (
        "Provide a balanced analysis covering both pros and cons. Don't pre-commit "
        "to a verdict; let the evidence drive it.\n\n"
    ),
}


def _build_synthesis_prompt(question: str, votes: list[dict]) -> str:
    """Compose the synthesizer's input from per-agent votes."""
    parts = [f"## Question\n{question}\n\n## Agent responses\n"]
    for i, v in enumerate(votes, 1):
        agent = v.get("agent", "unknown")
        if v.get("status") == "success":
            stance = v.get("metadata", {}).get("stance", "")
            stance_label = f" (stance={stance})" if stance else ""
            parts.append(f"\n### Vote {i} — {agent}{stance_label}\n{v.get('response', '')}\n")
        else:
            parts.append(f"\n### Vote {i} — {agent} (FAILED)\n")
    parts.append(
        "\n## Task\nSynthesize a verdict from these responses. Highlight where they "
        "agree, where they disagree, and which arguments are most load-bearing. "
        "End with a clear recommendation."
    )
    return "".join(parts)


@_server.mcp.tool()
async def consensus(
    agents: list[str],
    question: str,
    stances: list[str] | None = None,
    persona: str = "default",
    synthesizer: str | None = None,
    timeout_seconds: float | None = None,
) -> dict:
    """Multi-agent verdict with optional stance assignment + optional synthesis.

    Use cases:
      - Force productive disagreement: ``stances=["for", "against", "neutral"]``
      - Lightweight cross-validation when ``debate`` is overkill (one round per agent)
      - Explicitly named perspectives instead of implicit consensus

    Distinct from ``consult_parallel`` because each agent can get a stance-steered
    prompt; distinct from ``debate`` (IT-003) because it's one round, not round-robin.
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
            "error": {"type": "empty_input", "message": "agents[] required"},
        }
    if not question.strip():
        return {
            "status": "error",
            "error": {"type": "empty_input", "message": "question required"},
        }

    if stances is not None:
        if len(stances) != len(agents):
            return {
                "status": "error",
                "error": {
                    "type": "stances_mismatch",
                    "message": f"stances length ({len(stances)}) must match agents length ({len(agents)})",
                },
            }
        invalid = [s for s in stances if s not in VALID_STANCES]
        if invalid:
            return {
                "status": "error",
                "error": {
                    "type": "invalid_stance",
                    "message": f"Invalid stance(s) {invalid}; valid: {sorted(VALID_STANCES)}",
                },
            }

    log.info(
        "consensus: agents=%s stances=%s synthesizer=%s persona=%s",
        agents, stances, synthesizer, persona,
    )

    pairs: list[tuple[str, str]] = []
    for i, agent_name in enumerate(agents):
        stance = stances[i] if stances else None
        prefix = _STANCE_PREFIX[stance] if stance else ""
        pairs.append((agent_name, f"{prefix}{question}"))

    start = time.monotonic()
    votes = await run_parallel_with_prompts(pairs, persona_name=persona, timeout=timeout_seconds)
    wall = time.monotonic() - start

    # Stamp each vote with its assigned stance (if any) for downstream synthesis.
    if stances:
        for vote, stance in zip(votes, stances, strict=True):
            vote.setdefault("metadata", {})["stance"] = stance

    response: dict = {
        "status": overall_status(votes),
        "votes": votes,
        "summary": parallel_summary(votes, wall),
    }

    if synthesizer:
        synth_prompt = _build_synthesis_prompt(question, votes)
        synth_result = await run_with_persona(
            synthesizer, synth_prompt, persona_name=persona, timeout=timeout_seconds,
        )
        response["synthesis"] = synth_result
        # Promote synthesis status to top-level if all votes failed but synthesizer ok.
        if response["status"] == "error" and synth_result.get("status") == "success":
            response["status"] = "partial"

    return response
