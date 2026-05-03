"""``planner`` MCP tool — structured task decomposition (IT-004/A-02).

Wraps an agent invocation with the ``planner`` persona which instructs strict JSON
output. The tool parses the response into a structured ``{summary, tasks: [...]}``
shape; on parse failure it returns the raw response with a ``parse_error`` flag so the
caller can fall back to manual reading instead of failing outright.
"""

from __future__ import annotations

import json
import logging
import re

from consult_mcp import server as _server
from consult_mcp.tools._common import run_with_persona

log = logging.getLogger("consult_mcp.tools.planner")

VALID_DEPTHS = {"flat", "tree"}
VALID_SIZES = {"S", "M", "L"}

_FENCED_JSON_RE = re.compile(r"```(?:json)?\s*\n(.*?)\n```", re.DOTALL | re.IGNORECASE)


def _depth_prefix(depth: str) -> str:
    if depth == "flat":
        return (
            "Output a FLAT task list — set every task's depends_on to []. "
            "Don't model dependencies even if they exist.\n\n"
        )
    return (
        "Model task dependencies via depends_on. Aim for parallelizable tasks where "
        "possible (broad fan-out, narrow chokepoints).\n\n"
    )


def _extract_json_object(text: str) -> str | None:
    """Find the first JSON object in text (fenced or inline)."""
    fence = _FENCED_JSON_RE.search(text)
    if fence:
        return fence.group(1).strip()

    start = text.find("{")
    if start == -1:
        return None
    depth = 0
    in_string = False
    escape = False
    for i in range(start, len(text)):
        ch = text[i]
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
    return None


def _parse_plan(text: str, *, depth: str) -> dict | None:
    """Parse + validate the plan JSON. Returns None on failure."""
    candidate = _extract_json_object(text)
    if candidate is None:
        return None
    try:
        data = json.loads(candidate)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    raw_tasks = data.get("tasks")
    if not isinstance(raw_tasks, list):
        return None

    tasks: list[dict] = []
    for entry in raw_tasks:
        if not isinstance(entry, dict):
            continue
        task_id = entry.get("id")
        title = entry.get("title")
        if not isinstance(task_id, str) or not task_id.strip():
            continue
        if not isinstance(title, str) or not title.strip():
            continue
        depends_on = entry.get("depends_on") or []
        if not isinstance(depends_on, list):
            depends_on = []
        depends_on = [d for d in depends_on if isinstance(d, str)]
        if depth == "flat":
            depends_on = []
        size = entry.get("estimated_size", "M")
        if size not in VALID_SIZES:
            size = "M"
        tasks.append({
            "id": task_id.strip(),
            "title": title.strip(),
            "depends_on": depends_on,
            "estimated_size": size,
        })

    if not tasks:
        return None

    summary = data.get("summary", "")
    return {
        "summary": summary.strip() if isinstance(summary, str) else "",
        "tasks": tasks,
    }


@_server.mcp.tool()
async def planner(
    agent: str,
    problem: str,
    depth: str = "tree",
    timeout_seconds: float | None = None,
) -> dict:
    """Decompose a problem into atomic tasks with optional dependencies.

    Use cases:
      - Break a feature request into ordered work items before implementation
      - Surface parallelizable branches in a multi-step task
      - Get a starting structure that the orchestrator can iterate on

    ``depth="flat"`` returns a flat list (depends_on=[] always); ``depth="tree"``
    (default) lets the agent model dependencies for parallel execution.
    """
    if _server._AGENTS is None or _server._PERSONAS is None:
        return _err("server_not_initialized", "Agent/persona registries not loaded.")

    if agent not in _server._AGENTS.names():
        return _err(
            "unknown_agent",
            f"Unknown agent {agent!r}. Available: {_server._AGENTS.names()}",
        )

    if depth not in VALID_DEPTHS:
        return _err(
            "invalid_depth",
            f"depth must be one of {sorted(VALID_DEPTHS)}; got {depth!r}",
        )

    if not problem.strip():
        return _err("empty_input", "problem required")

    prompt = f"{_depth_prefix(depth)}## Problem\n{problem.strip()}"
    log.info("planner: agent=%s depth=%s problem_len=%d", agent, depth, len(problem))

    raw = await run_with_persona(
        agent_name=agent,
        prompt=prompt,
        persona_name="planner",
        timeout=timeout_seconds,
    )
    if raw.get("status") != "success":
        return raw  # propagate error

    parsed = _parse_plan(raw.get("response", ""), depth=depth)
    if parsed is None:
        log.warning("planner: agent=%s parse_error=true", agent)
        return {
            "status": "success",
            "agent": agent,
            "raw_response": raw.get("response", ""),
            "parse_error": True,
            "metadata": raw.get("metadata", {}),
        }

    log.info(
        "planner: agent=%s depth=%s tasks=%d parse_ok=true",
        agent, depth, len(parsed["tasks"]),
    )
    return {
        "status": "success",
        "agent": agent,
        "plan": parsed,
        "depth": depth,
        "metadata": raw.get("metadata", {}),
    }


def _err(type_: str, message: str) -> dict:
    return {"status": "error", "error": {"type": type_, "message": message}}


# Internal alias used by ``delegate_implementation`` (IT-010). The MCP-exposed
# ``planner`` symbol IS the implementation — ``@mcp.tool()`` is registration only,
# not a wrapper. ``_planner_impl`` makes the import in composite tools explicit.
_planner_impl = planner
