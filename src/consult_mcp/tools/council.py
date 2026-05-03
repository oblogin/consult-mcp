"""``council`` MCP tool — atomic 3-stage analysis (IT-003/F-01).

Inspired by llm-council-mcp's pattern but simplified to use our agent registry:

- **Stage 1 — Independent answers**: each agent answers the question in parallel.
- **Stage 2 — Cross-rank (anonymized)**: each agent ranks the Stage 1 responses
  presented as ``Response A``/``B``/``C``... (no agent names).
- **Stage 3 — Synthesis**: the chairman (default = first agent) reads Stage 1 + 2
  and synthesizes a final verdict.

One MCP call, synchronous for caller, ~min latency. For long deliberation use
``debate_start`` instead.
"""

from __future__ import annotations

import json
import logging
import re
import uuid
from typing import Any

from consult_mcp import server as _server
from consult_mcp.debate.state import CancellationRegistry
from consult_mcp.tools._common import (
    run_parallel,
    run_with_persona,
)
from consult_mcp.tools._streaming import ProgressBridge

log = logging.getLogger("consult_mcp.tools.council")

# Match: ``[1, 2, 3]`` or ``[A, B, C]`` or ``["Response A", ...]``.
_RANKING_LIST_RE = re.compile(r"\[[^\]]+\]")


def _anonymize_responses(stage1: list[dict]) -> tuple[str, list[str]]:
    """Render successful Stage 1 responses as Response A/B/C/... blob.

    Returns ``(anonymized_text, ordered_labels)`` where labels are aligned with the
    successful indices in stage1 — the chairman doesn't get to know which agent is
    which.
    """
    parts: list[str] = []
    labels: list[str] = []
    for vote in stage1:
        if vote.get("status") != "success":
            continue
        label = chr(ord("A") + len(labels))
        parts.append(f"### Response {label}\n{vote.get('response', '')}\n")
        labels.append(label)
    return "\n".join(parts), labels


def _classify_ranking_parse(text: str) -> str:
    """Heuristic: did the agent emit valid JSON, fuzzy markers, or unparseable text?"""
    if not text or not text.strip():
        return "unparseable"
    # Strict JSON parse first.
    try:
        json.loads(text.strip())
        return "json"
    except json.JSONDecodeError:
        pass
    # Fuzzy: any [...] list-shaped substring or "Response X" reference.
    if _RANKING_LIST_RE.search(text) or re.search(r"\bResponse [A-Z]\b", text):
        return "fuzzy"
    return "unparseable"


@_server.mcp.tool()
async def council(
    agents: list[str],
    question: str,
    chairman: str | None = None,
    persona: str = "default",
    timeout_seconds: float | None = None,
    council_id: str | None = None,
    ctx: Any | None = None,
) -> dict:
    """3-stage council: independent → cross-rank (anonymized) → synthesis.

    Use cases:
      - Atomic deliberation when you don't want to manage poll/cancel state
      - 3-perspective review with explicit ranking step (reduces first-mover bias)
      - Quick consensus that's stronger than ``consult_parallel`` but lighter than ``debate``

    ``council_id`` registers a cancellation watermark with
    ``CancellationRegistry``. To cancel an in-flight council, the caller must
    supply the id upfront and then bump the counter via
    ``CancellationRegistry.request_cancel(id)`` from another in-process caller.
    The MCP-exposed ``debate_cancel`` tool does NOT cover council ids — it
    looks up ``DebateStore`` which has no council entries. Cancellation is
    honoured **between stages only**; running subprocesses are never killed
    mid-stage.

    ``ctx`` is the FastMCP-injected context. When the client supports progress
    notifications it sees three events (one per stage); otherwise emit is a
    silent no-op.

    Returns a dict with ``status`` ∈ {``success``, ``cancelled``, ``failed``}
    plus ``partial: True`` when results are degraded (some stage1 vote failed,
    or stage3 chairman failed). ``failed`` is reserved for "all stage1 voters
    failed" — the council had nothing to deliberate on.
    """
    if _server._AGENTS is None or _server._PERSONAS is None:
        return _err("server_not_initialized", "Agent/persona registries not loaded.")

    if not isinstance(agents, list) or not (2 <= len(agents) <= 6):
        return _err(
            "invalid_agents_count",
            f"agents must be a list of 2-6 names; got {len(agents) if isinstance(agents, list) else type(agents).__name__}",
        )
    available = _server._AGENTS.names()
    unknown = [a for a in agents if a not in available]
    if unknown:
        return _err("unknown_agent", f"unknown agent(s) {unknown}; available: {available}")

    if not question.strip():
        return _err("empty_input", "question required")

    chairman_name = chairman or agents[0]
    if chairman_name not in available:
        return _err(
            "unknown_chairman",
            f"unknown chairman {chairman_name!r}; available: {available}",
        )

    # Cancellation registration — register BEFORE the first stage so an
    # external `debate_cancel(council_id)` racing with us is observable.
    if council_id is None:
        council_id = f"council-{uuid.uuid4().hex}"
    cancel_reg = CancellationRegistry.get()
    snapshot = cancel_reg.snapshot(council_id)
    bridge = ProgressBridge(ctx)

    log.info(
        "council: id=%s agents=%s chairman=%s question_len=%d ctx=%s",
        council_id, agents, chairman_name, len(question),
        "yes" if ctx is not None else "no",
    )

    try:
        # ---- Stage 1: independent answers (parallel) ----
        stage1 = await run_parallel(
            agents,
            question.strip(),
            persona_name=persona,
            timeout=timeout_seconds,
        )
        succeeded_s1 = sum(1 for r in stage1 if r["status"] == "success")
        log.info("council %s stage1: agents=%s succeeded=%d", council_id, agents, succeeded_s1)
        await bridge.report(1, 3, f"Stage 1: {succeeded_s1}/{len(agents)} succeeded")

        successful = [r for r in stage1 if r["status"] == "success"]
        if not successful:
            return {
                "status": "failed",
                "error": {"type": "all_stage1_failed", "message": "every Stage 1 agent failed"},
                "council_id": council_id,
                "stage1": stage1,
                "partial": True,
            }

        # Cancel checkpoint between Stage 1 → Stage 2.
        if cancel_reg.is_cancelled_since(council_id, snapshot):
            return _cancelled_shape(council_id, "stage_2", stage1=stage1)

        # ---- Stage 2: cross-rank (parallel, anonymized prompts to each agent) ----
        anonymized, labels = _anonymize_responses(stage1)
        rank_prompt = (
            "## Question\n"
            f"{question}\n\n"
            "## Candidate responses\n\n"
            f"{anonymized}\n\n"
            "## Task\nRank these responses by quality, best to worst. Output a JSON array "
            f"of labels (e.g. {labels}). Optionally add a short justification per label "
            "after the array. The labels are anonymous — do NOT speculate which agent wrote "
            "which response."
        )
        stage2 = await run_parallel(
            agents,
            rank_prompt,
            persona_name=persona,
            timeout=timeout_seconds,
        )
        parse_summary = {"json": 0, "fuzzy": 0, "unparseable": 0}
        for entry in stage2:
            if entry.get("status") != "success":
                entry["parse_status"] = "unparseable"
                parse_summary["unparseable"] += 1
                continue
            cls = _classify_ranking_parse(entry.get("response", ""))
            entry["parse_status"] = cls
            parse_summary[cls] += 1
        log.info("council %s stage2: parse_summary=%s", council_id, parse_summary)
        await bridge.report(2, 3, f"Stage 2: rankings parsed ({parse_summary})")

        # Cancel checkpoint between Stage 2 → Stage 3.
        if cancel_reg.is_cancelled_since(council_id, snapshot):
            return _cancelled_shape(council_id, "stage_3", stage1=stage1, stage2=stage2,
                                    stage2_parse_summary=parse_summary, labels=labels)

        # ---- Stage 3: chairman synthesis ----
        synthesis_prompt = _build_synthesis_prompt(
            question=question,
            stage1=stage1,
            stage2=stage2,
            rankings_unparseable=(parse_summary["json"] + parse_summary["fuzzy"] == 0),
        )
        stage3 = await run_with_persona(
            agent_name=chairman_name,
            prompt=synthesis_prompt,
            persona_name=persona,
            timeout=timeout_seconds,
        )
        log.info("council %s stage3: chairman=%s status=%s",
                 council_id, chairman_name, stage3.get("status"))
        await bridge.report(3, 3, f"Stage 3: synthesis done by {chairman_name}")

        # ---- top-level rollup ----
        s1_failed = any(r.get("status") != "success" for r in stage1)
        s3_ok = stage3.get("status") == "success"
        if s3_ok and not s1_failed:
            top_status = "success"
            partial = False
        elif s3_ok:
            # Stage 3 produced a verdict but with degraded input.
            top_status = "success"
            partial = True
        else:
            # Chairman failed — best-effort with stage 1/2 raw data only.
            top_status = "failed"
            partial = True

        out: dict[str, Any] = {
            "status": top_status,
            "council_id": council_id,
            "question": question,
            "stage1": stage1,
            "stage2": stage2,
            "stage3": stage3,
            "stage2_parse_summary": parse_summary,
            "labels": labels,
            "chairman": chairman_name,
        }
        if partial:
            out["partial"] = True
        return out
    except Exception as exc:  # noqa: BLE001 — last-resort net for the never-raises contract
        log.exception("council %s: unhandled exception", council_id)
        return {
            "status": "failed",
            "council_id": council_id,
            "error": {"type": "internal", "message": repr(exc)},
            "partial": True,
        }
    finally:
        # Always release the registry entry so it doesn't leak across many
        # councils on a long-lived server.
        cancel_reg.release(council_id)


def _cancelled_shape(council_id: str, stage_failed: str, **partials: Any) -> dict:
    """Standard cancelled-council response (IT-008/C-01 taxonomy)."""
    out: dict[str, Any] = {
        "status": "cancelled",
        "council_id": council_id,
        "stage_failed": stage_failed,
        "partial": True,
    }
    out.update(partials)
    return out


def _build_synthesis_prompt(
    *,
    question: str,
    stage1: list[dict],
    stage2: list[dict],
    rankings_unparseable: bool,
) -> str:
    parts = [f"## Question\n{question}\n\n## Council responses (Stage 1)\n"]
    for i, vote in enumerate(stage1, 1):
        agent = vote.get("agent", "unknown")
        if vote.get("status") == "success":
            parts.append(f"\n### Vote {i} — {agent}\n{vote.get('response', '')}\n")
        else:
            parts.append(f"\n### Vote {i} — {agent} (FAILED)\n")

    parts.append("\n## Council rankings (Stage 2)\n")
    for vote in stage2:
        agent = vote.get("agent", "unknown")
        if vote.get("status") == "success":
            parts.append(f"\n### Ranking from {agent}\n{vote.get('response', '')}\n")
        else:
            parts.append(f"\n### Ranking from {agent} (FAILED)\n")

    if rankings_unparseable:
        parts.append(
            "\n*Note: rankings from Stage 2 may be informal or unstructured — use them "
            "as qualitative signals, not strict order.*\n"
        )

    parts.append(
        "\n## Task\nYou are the Chairman. Read all responses and rankings above, then "
        "produce a synthesised verdict: where the council agrees, where it disagrees, "
        "which arguments are most load-bearing, and your recommended answer."
    )
    return "".join(parts)


def _err(type_: str, message: str) -> dict:
    return {"status": "error", "error": {"type": type_, "message": message}}
