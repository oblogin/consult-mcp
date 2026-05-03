"""Shared helpers used by all MCP tools — single source of truth for CLI invocation.

Three primitives:

- ``load_files_into_prompt(files, max_per_file, max_total)`` — read multiple files,
  concatenate with ``=== <path> ===`` separators, enforce size limits.
- ``run_with_persona(agent_name, prompt, persona_name, timeout)`` — resolve agent +
  persona, invoke, return a standard result dict (status/agent/persona/response/...).
- ``run_parallel(agents, prompt, persona_name, timeout)`` — fan-out via
  ``asyncio.gather`` preserving input order.

All tools (``consult``, ``consult_parallel``, and the IT-002 specialized tools) call
into these helpers — no per-tool reimplementation of agent dispatch or error mapping.
"""

from __future__ import annotations

import asyncio
import logging
import time
from pathlib import Path

from consult_mcp import server as _server
from consult_mcp.agents.base import CLIAgentError

log = logging.getLogger("consult_mcp.tools._common")

DEFAULT_MAX_PER_FILE = 100_000  # 100 KB
DEFAULT_MAX_TOTAL = 500_000  # 500 KB


def load_files_into_prompt(
    files: list[str],
    max_per_file: int = DEFAULT_MAX_PER_FILE,
    max_total: int = DEFAULT_MAX_TOTAL,
) -> str:
    """Read each file, concatenate with ``=== <path> ===\\n<content>\\n\\n`` framing.

    Raises:
        FileNotFoundError: when any path doesn't exist or isn't a file.
        ValueError("file_too_large"): single file exceeds ``max_per_file`` bytes.
        ValueError("total_too_large"): cumulative size exceeds ``max_total`` bytes.
    """
    parts: list[str] = []
    total_bytes = 0
    for path_str in files:
        path = Path(path_str)
        if not path.is_file():
            raise FileNotFoundError(path_str)
        size = path.stat().st_size
        if size > max_per_file:
            raise ValueError("file_too_large")
        total_bytes += size
        if total_bytes > max_total:
            raise ValueError("total_too_large")
        # Use forward slashes for header consistency across platforms.
        header = path.as_posix()
        content = path.read_text(encoding="utf-8", errors="replace")
        parts.append(f"=== {header} ===\n{content}\n\n")
    return "".join(parts)


async def run_with_persona(
    agent_name: str,
    prompt: str,
    persona_name: str = "default",
    timeout: float | None = None,
) -> dict:
    """Invoke one CLI agent with a resolved persona; return a standard result dict.

    Result shape on success::

        {"status": "success", "agent": ..., "persona": ...,
         "response": ..., "metadata": {"duration_seconds": ..., "returncode": ...}}

    Result shape on error::

        {"status": "error", "agent": ...,
         "error": {"type": <unknown_agent|timeout|cli_error|internal|server_not_initialized>,
                   "message": ..., "returncode"?: ..., "stderr_excerpt"?: ...}}
    """
    agents = _server._AGENTS
    personas = _server._PERSONAS
    if agents is None or personas is None:
        return {
            "status": "error",
            "error": {
                "type": "server_not_initialized",
                "message": "Agent/persona registries not loaded — server bootstrap incomplete.",
            },
        }

    if agent_name not in agents.names():
        return {
            "status": "error",
            "agent": agent_name,
            "error": {
                "type": "unknown_agent",
                "message": f"Unknown agent {agent_name!r}. Available: {agents.names()}",
            },
        }

    try:
        persona_obj = personas.get(persona_name)
    except KeyError:
        if persona_name == "default":
            # Don't log "falling back to 'default'" when the user already asked for it —
            # it's the missing persona, not the fallback.
            return {
                "status": "error",
                "agent": agent_name,
                "error": {
                    "type": "server_not_initialized",
                    "message": "'default' persona is missing — persona registry is broken.",
                },
            }
        log.warning("Unknown persona %r, falling back to 'default'", persona_name)
        try:
            persona_obj = personas.get("default")
        except KeyError:
            return {
                "status": "error",
                "agent": agent_name,
                "error": {
                    "type": "server_not_initialized",
                    "message": (
                        f"Persona {persona_name!r} unknown and 'default' persona is also "
                        "missing — persona registry is broken."
                    ),
                },
            }

    log.info(
        "run_with_persona: agent=%s persona=%s prompt_len=%d",
        agent_name, persona_obj.name, len(prompt),
    )

    try:
        out = await agents.get(agent_name).run(
            prompt=prompt,
            system_prompt=persona_obj.system_prompt,
            timeout=timeout,
        )
    except CLIAgentError as exc:
        return {
            "status": "error",
            "agent": agent_name,
            "error": {
                "type": exc.kind,
                "message": str(exc),
                "returncode": exc.returncode,
                "stderr_excerpt": (exc.stderr or "")[:500],
            },
        }
    except Exception as exc:  # noqa: BLE001 — last-resort guard so the server stays up
        log.exception("Unexpected error in run_with_persona")
        return {
            "status": "error",
            "agent": agent_name,
            "error": {"type": "internal", "message": str(exc)},
        }

    return {
        "status": "success",
        "agent": agent_name,
        "persona": persona_obj.name,
        "response": out.content,
        "metadata": {
            "duration_seconds": round(out.duration_seconds, 3),
            "returncode": out.returncode,
        },
    }


async def run_parallel(
    agents: list[str],
    prompt: str,
    persona_name: str = "default",
    timeout: float | None = None,
) -> list[dict]:
    """Fan-out the same prompt to all ``agents`` in parallel; preserve input order.

    Returns a list of per-agent result dicts (same shape as ``run_with_persona``).
    Duplicates in ``agents`` are NOT deduplicated — each entry runs independently.
    """
    return await asyncio.gather(
        *[run_with_persona(a, prompt, persona_name, timeout) for a in agents]
    )


async def run_parallel_with_prompts(
    pairs: list[tuple[str, str]],
    persona_name: str = "default",
    timeout: float | None = None,
) -> list[dict]:
    """Fan-out where each agent gets its own prompt (e.g. stance-steered consensus).

    Args:
        pairs: list of ``(agent_name, prompt)`` tuples; per-tuple prompt is sent to that agent.
        persona_name: shared persona applied to every call.
        timeout: shared timeout per call.

    Returns: list of per-call result dicts in input order.
    """
    return await asyncio.gather(
        *[run_with_persona(a, p, persona_name, timeout) for a, p in pairs]
    )


def parallel_summary(results: list[dict], wall_time_seconds: float) -> dict:
    """Build the standard summary dict for a fan-out result list.

    Returned shape::

        {"total": N, "succeeded": K, "failed": N-K,
         "wall_time_seconds": ..., "max_duration_seconds": ...}

    Used by ``consult_parallel`` and IT-002 ``codereview``/``consensus`` for consistency.
    """
    succeeded = sum(1 for r in results if r.get("status") == "success")
    return {
        "total": len(results),
        "succeeded": succeeded,
        "failed": len(results) - succeeded,
        "wall_time_seconds": round(wall_time_seconds, 3),
        "max_duration_seconds": max(
            (r.get("metadata", {}).get("duration_seconds", 0.0) for r in results),
            default=0.0,
        ),
    }


def overall_status(results: list[dict]) -> str:
    """Map per-agent results to top-level status: success | partial | error."""
    succeeded = sum(1 for r in results if r.get("status") == "success")
    if not results:
        return "error"
    if succeeded == len(results):
        return "success"
    if succeeded == 0:
        return "error"
    return "partial"


def time_block_start() -> float:
    """Convenience wrapper for ``time.monotonic()``; lets tools time wall-clock spans."""
    return time.monotonic()
