"""``debate_export`` MCP tool — render an archived debate as portable markdown / json.

Reads from memory first, then archive (same lookup order as ``debate_status`` /
``debate_replay``). All formatting is local — no LLM calls.

Markdown output is YAML-frontmatter + GFM-friendly transcript: frontmatter is
serialised via ``yaml.safe_dump`` so user-controlled fields (``topic``,
``agent_name``, ``error_message``) cannot break it through ``:``, ``\\n`` or ``---``.

JSON output is the stable ``ExportPayload`` v1 schema (see
``consult_mcp.debate.export_state``). Consumers may pin to ``schema_version=1``.

Size protection: ``truncate_body_chars`` shortens per-turn bodies; total output
> 5 MB returns ``payload_too_large`` so the MCP transport doesn't choke.
"""

from __future__ import annotations

import json
import logging
from typing import Any

import yaml

from consult_mcp import server as _server
from consult_mcp.debate.archive import archive_load
from consult_mcp.debate.export_state import DebateExportState, ExportTurn
from consult_mcp.debate.state import DebateStore

log = logging.getLogger("consult_mcp.tools.debate_export")

# Hard upper bound on the rendered string the tool will return. Above this we
# refuse to ship it back through MCP and ask the caller to set
# ``truncate_body_chars``.
MAX_OUTPUT_BYTES = 5 * 1024 * 1024  # 5 MiB
TRUNCATION_SUFFIX = "\n\n... (truncated)"


@_server.mcp.tool()
async def debate_export(
    debate_id: str,
    format: str = "md",
    truncate_body_chars: int | None = None,
) -> dict:
    """Render an archived/active debate as portable markdown or JSON.

    ``format``:
      - ``"md"`` — YAML-frontmatter + transcript markdown (default)
      - ``"json"`` — stable ``ExportPayload`` v1 dict

    ``truncate_body_chars`` shortens per-turn ``body`` to at most N characters
    (suffix ``"... (truncated)"`` added). Use to keep response under MCP transport
    limits when transcripts are large.
    """
    if format not in ("md", "json"):
        return {
            "status": "error",
            "error": {
                "type": "invalid_format",
                "message": f"format must be 'md' or 'json'; got {format!r}",
            },
        }

    if truncate_body_chars is not None and truncate_body_chars < 0:
        return {
            "status": "error",
            "error": {
                "type": "invalid_truncate",
                "message": "truncate_body_chars must be non-negative",
            },
        }

    state = await DebateStore.get().get_by_id(debate_id)
    source: str
    if state is not None:
        source = "memory"
    else:
        state = await archive_load(debate_id)
        source = "archive"
    if state is None:
        return {
            "status": "error",
            "error": {
                "type": "not_found",
                "message": f"no debate with id {debate_id!r} in memory or archive",
            },
        }

    export = DebateExportState.from_state(state, source=source)  # type: ignore[arg-type]
    if truncate_body_chars is not None:
        export = _truncate_bodies(export, truncate_body_chars)

    if format == "json":
        payload = export.to_dict()
        # Exact UTF-8 byte size — earlier `_approx_json_bytes` undercounted
        # `error_message`, `topic`, JSON escaping, and multi-byte chars, letting
        # oversized payloads slip past the 5 MiB cap.
        json_bytes = len(json.dumps(payload, ensure_ascii=False).encode("utf-8"))
        return _check_size(
            {"status": "success", "debate_id": debate_id, "format": "json", "content": payload},
            json_bytes,
            debate_id=debate_id,
            turn_count=export.turn_count,
        )

    md = _render_markdown(export)
    return _check_size(
        {"status": "success", "debate_id": debate_id, "format": "md", "content": md},
        len(md.encode("utf-8")),
        debate_id=debate_id,
        turn_count=export.turn_count,
    )


# ---------------------------------------------------------------------------
# Markdown rendering
# ---------------------------------------------------------------------------


def _render_markdown(export: DebateExportState) -> str:
    """Render ``DebateExportState`` as YAML-frontmatter + sectioned transcript."""
    frontmatter = _safe_frontmatter(export)
    parts = [frontmatter]
    if export.state == "running":
        parts.append(
            "> ⚠️ Debate is still running — this is a snapshot at "
            f"{export.started_at}.\n"
        )
    parts.append(f"# {_escape_topic_for_heading(export.topic)}\n")
    if not export.turns:
        parts.append("_No turns recorded._\n")
    else:
        for turn in export.turns:
            parts.append(_render_turn(turn))
    return "\n".join(parts)


def _safe_frontmatter(export: DebateExportState) -> str:
    """Generate YAML frontmatter through ``yaml.safe_dump`` (no manual f-strings).

    Keeps ``topic`` out of frontmatter — heading-rendered separately so a topic
    containing ``\\n``, ``:`` or ``---`` can't poison the metadata block.
    """
    meta: dict[str, Any] = {
        "schema_version": export.schema_version,
        "debate_id": export.debate_id,
        "state": export.state,
        "started_at": export.started_at,
        "finished_at": export.finished_at,
        "agents": list(export.agents),
        "max_turns": export.max_turns,
        "terminated_by": export.terminated_by,
        "turn_count": export.turn_count,
        "source": export.source,
    }
    body = yaml.safe_dump(meta, sort_keys=False, default_flow_style=False, allow_unicode=True)
    return f"---\n{body}---\n"


def _escape_topic_for_heading(topic: str) -> str:
    """Strip newlines and BOM so a topic with ``\\n`` doesn't fork the document.

    Markdown heading is a single line; we collapse whitespace runs to one space.
    """
    return " ".join(topic.lstrip("﻿").split())


def _render_turn(turn: ExportTurn) -> str:
    """One turn → markdown section. Body is emitted as-is to preserve fidelity."""
    if turn.status == "success":
        duration = (
            f" (took {turn.duration_seconds:.2f}s)"
            if turn.duration_seconds is not None
            else ""
        )
        header = f"## Turn {turn.n} — {turn.agent}{duration}\n"
        return header + (turn.body or "_(empty response)_") + "\n"
    # Failed turn: header + callout, no duration suffix (often missing).
    header = f"## Turn {turn.n} — {turn.agent} (FAILED)\n"
    # Normalise CRLF and lone CR before escaping LF — Windows-origin error
    # messages would otherwise leave a raw CR that breaks markdown rendering.
    msg = (turn.error_message or "no error message").replace("\r\n", "\\n").replace("\r", "\\n").replace("\n", "\\n")
    callout = f"> **FAILED:** {msg}\n"
    body = (turn.body or "").rstrip()
    if body:
        return header + callout + "\n" + body + "\n"
    return header + callout


# ---------------------------------------------------------------------------
# Truncation + size guard
# ---------------------------------------------------------------------------


def _truncate_bodies(export: DebateExportState, max_chars: int) -> DebateExportState:
    """Return a copy with each turn's body capped to ``max_chars``.

    Capping is per-turn (caller-friendly); a single huge turn still fits when
    a smaller cap is set. We keep the suffix even for already-short bodies that
    happen to equal ``max_chars`` — small price for a unambiguous signal.
    """
    truncated_turns: list[ExportTurn] = []
    for t in export.turns:
        body = t.body or ""
        if len(body) > max_chars:
            body = body[:max_chars] + TRUNCATION_SUFFIX
        truncated_turns.append(
            ExportTurn(
                n=t.n,
                agent=t.agent,
                duration_seconds=t.duration_seconds,
                status=t.status,
                body=body,
                error_message=t.error_message,
            )
        )
    return DebateExportState(
        schema_version=export.schema_version,
        debate_id=export.debate_id,
        state=export.state,
        started_at=export.started_at,
        finished_at=export.finished_at,
        agents=export.agents,
        max_turns=export.max_turns,
        terminated_by=export.terminated_by,
        turn_count=export.turn_count,
        topic=export.topic,
        turns=truncated_turns,
        source=export.source,
    )


def _check_size(
    response: dict, byte_size: int, *, debate_id: str, turn_count: int,
) -> dict:
    """Reject responses above ``MAX_OUTPUT_BYTES``."""
    if byte_size > MAX_OUTPUT_BYTES:
        log.warning(
            "debate_export: id=%s payload too large (%d bytes); refusing",
            debate_id, byte_size,
        )
        return {
            "status": "error",
            "error": {
                "type": "payload_too_large",
                "message": (
                    f"export size {byte_size} bytes exceeds {MAX_OUTPUT_BYTES}. "
                    "Pass truncate_body_chars=<N> to shorten per-turn bodies."
                ),
                "approx_bytes": byte_size,
                "limit": MAX_OUTPUT_BYTES,
            },
        }
    log.info(
        "debate_export: id=%s format=%s bytes=%d turns=%d",
        debate_id, response["format"], byte_size, turn_count,
    )
    return response
