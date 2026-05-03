"""Pure markdown renderer for ``planner`` output (IT-010/A-01).

Used by ``delegate_implementation`` to feed a structured plan into ``implement``
without invoking another LLM in the middle. The function is deterministic, side-
effect free, and accepts both shapes returned by the ``planner`` tool:

  - bare:    ``{"summary": str | None, "tasks": [...]}``
  - wrapped: ``{"plan": {"summary": ..., "tasks": [...]}, ...}``

Invalid task entries (missing ``id`` or ``title``) are skipped with a warning;
the function never raises.
"""

from __future__ import annotations

import logging
from typing import Any

log = logging.getLogger("consult_mcp.tools._plan_renderer")


def render_plan_to_markdown(plan: dict[str, Any]) -> str:
    """Render a planner result into a markdown plan suitable for ``implement``.

    Output format::

        # Implementation plan

        > Decompose: <summary>

        ## Tasks

        ### T1 — Add Pydantic model (size: XS)
        - depends_on: —

        ### T2 — Wire route (size: S)
        - depends_on: T1
    """
    inner = plan.get("plan") if isinstance(plan.get("plan"), dict) else plan
    summary = inner.get("summary") or ""
    tasks_raw = inner.get("tasks")
    tasks = tasks_raw if isinstance(tasks_raw, list) else []

    lines: list[str] = ["# Implementation plan", ""]
    if isinstance(summary, str) and summary.strip():
        lines.append(f"> Decompose: {summary.strip()}")
        lines.append("")

    if not tasks:
        lines.append("_No tasks emitted by planner._")
        return "\n".join(lines) + "\n"

    lines.append("## Tasks")
    lines.append("")
    for entry in tasks:
        if not isinstance(entry, dict):
            log.warning("render_plan: skipping non-dict task entry: %r", entry)
            continue
        task_id = entry.get("id")
        title = entry.get("title")
        if not isinstance(task_id, str) or not task_id.strip():
            log.warning("render_plan: skipping task with missing/non-string id")
            continue
        if not isinstance(title, str) or not title.strip():
            log.warning("render_plan: skipping task %r with missing/non-string title", task_id)
            continue

        size = entry.get("estimated_size")
        size_str = str(size) if size else "?"
        lines.append(f"### {task_id.strip()} — {title.strip()} (size: {size_str})")

        depends = entry.get("depends_on") or []
        if isinstance(depends, list) and depends:
            joined = ", ".join(str(d) for d in depends if d)
            lines.append(f"- depends_on: {joined}")
        else:
            lines.append("- depends_on: —")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


__all__ = ["render_plan_to_markdown"]
