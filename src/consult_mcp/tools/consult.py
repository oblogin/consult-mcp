"""``consult`` MCP tool — synchronous 1→1 invocation of one CLI agent."""

from __future__ import annotations

from consult_mcp import server as _server
from consult_mcp.tools._common import run_with_persona


@_server.mcp.tool()
async def consult(
    agent: str,
    prompt: str,
    persona: str = "default",
    timeout_seconds: float | None = None,
) -> dict:
    """Send a prompt to one CLI agent (claude/codex/gemini) and return its response.

    Use cases:
      - Quick second opinion on an idea or design
      - Ask a specific model for its take on a problem
      - Get help from an agent specialized via persona

    Available agents: claude, codex, gemini.
    Available personas: default, architect, reviewer, researcher, coder.
    """
    return await run_with_persona(
        agent_name=agent,
        prompt=prompt,
        persona_name=persona,
        timeout=timeout_seconds,
    )
