"""``delegate_implementation`` MCP tool — composite plan→implement→review (IT-010/A-02).

Single-call orchestration of three existing tools:

1. **Plan** — `_planner_impl` decomposes the task. If JSON parse fails the raw
   response is used as the plan-text (when non-empty); empty raw means stop.
2. **Implement** — `_implement_impl` writes code under ``CONSULT_MCP_ALLOWED_BASE``
   guard. Mutation flags activate only inside this stage.
3. **Review** — fan-out via `_diff_review_impl` (when a git diff is available)
   or `_codereview_impl` (mtime-mode fallback by ``modified_files``).

Composite is a thin orchestrator — all CLI invocations happen inside the four
existing tools' ``*_impl`` aliases. No new transport, no LLM in the middle of
the plan→implement handoff (the renderer is deterministic markdown).

See ``Docs/internal_contracts.md`` for the field schemas this tool relies on.
"""

from __future__ import annotations

import logging
import time
from typing import Any

from consult_mcp import server as _server
from consult_mcp.tools._plan_renderer import render_plan_to_markdown
from consult_mcp.tools._review_payload import extract_review_payload
from consult_mcp.tools.codereview import _codereview_impl
from consult_mcp.tools.diff_review import _diff_review_impl
from consult_mcp.tools.implement import _implement_impl
from consult_mcp.tools.planner import _planner_impl

log = logging.getLogger("consult_mcp.tools.delegate_implementation")

# Default candidate pool when ``reviewer_agents`` is omitted. Implementer is
# excluded from the resolved set so an agent doesn't review its own diff.
_DEFAULT_REVIEWER_POOL = ("claude", "gemini", "codex")


@_server.mcp.tool()
async def delegate_implementation(
    task: str,
    base_path: str,
    planner_agent: str = "claude",
    implementer_agent: str = "codex",
    reviewer_agents: list[str] | None = None,
    plan_depth: str = "tree",
    plan_timeout: float = 120.0,
    implement_timeout: float = 1800.0,
    review_timeout: float = 120.0,
    constraints: str = "",
) -> dict:
    """Plan → implement → review in one MCP call.

    The composite tool runs three stages sequentially:

      1. **Plan** via the ``planner`` tool (``planner_agent``).
      2. **Implement** via the ``implement`` tool (``implementer_agent``;
         mutation flags enabled). ``base_path`` must be allow-listed via
         ``CONSULT_MCP_ALLOWED_BASE`` exactly as for ``implement``.
      3. **Review** via ``diff_review`` or ``codereview`` (``reviewer_agents``,
         in parallel). Choice is automatic based on ``implement``'s output:
         a unified git diff routes to ``diff_review``; otherwise the list of
         modified files routes to ``codereview``.

    Returns one of:

      - ``{"status": "success", ...}`` — all three stages ok
      - ``{"status": "partial_success", ...}`` — implement ok, ≥1 reviewer
        failed or review skipped
      - ``{"status": "partial_error", "stage_failed": "implement", ...}`` —
        implement failed; review run best-effort against any partial diff
      - ``{"status": "error", "stage_failed": "plan", ...}`` — planner failed,
        downstream stages skipped

    The tool **never raises** — all errors are surfaced as structured fields.
    """
    if _server._AGENTS is None or _server._PERSONAS is None:
        return _err("server_not_initialized", "Agent/persona registries not loaded.")

    if not task.strip():
        return _err("empty_input", "task required")
    if not base_path.strip():
        return _err("empty_input", "base_path required")

    available = _server._AGENTS.names()
    if planner_agent not in available:
        return _err("unknown_agent", f"unknown planner_agent {planner_agent!r}; available: {available}")
    if implementer_agent not in available:
        return _err("unknown_agent", f"unknown implementer_agent {implementer_agent!r}; available: {available}")

    # Default-resolve reviewer_agents (mutable-default fix from review).
    if reviewer_agents is None:
        reviewer_agents = [
            a for a in _DEFAULT_REVIEWER_POOL
            if a != implementer_agent and a in available
        ][:2]
    elif not isinstance(reviewer_agents, list):
        return _err("invalid_argument", "reviewer_agents must be a list")
    else:
        for a in reviewer_agents:
            if a not in available:
                return _err("unknown_agent", f"unknown reviewer agent {a!r}; available: {available}")
        # Defensive: even if the caller explicitly listed the implementer as a
        # reviewer (e.g. by mistake), drop it — agents shouldn't review their
        # own diff. Surface the dropped name in metadata via the log line.
        deduped = [a for a in reviewer_agents if a != implementer_agent]
        if len(deduped) != len(reviewer_agents):
            log.warning(
                "delegate_implementation: dropped implementer %r from explicit reviewer_agents",
                implementer_agent,
            )
        reviewer_agents = deduped

    if plan_depth not in ("flat", "tree"):
        return _err("invalid_depth", f"plan_depth must be 'flat' or 'tree'; got {plan_depth!r}")

    durations: dict[str, float] = {}

    # ---- Stage 1: plan (wrapped — the docstring promises we never raise) ----
    t0 = time.monotonic()
    try:
        plan_result = await _planner_impl(
            agent=planner_agent,
            problem=task,
            depth=plan_depth,
            timeout_seconds=plan_timeout,
        )
    except Exception as exc:  # noqa: BLE001 — last-resort net for the never-raises contract
        log.exception("delegate_implementation: planner raised")
        durations["plan"] = round(time.monotonic() - t0, 3)
        return _error_shape(
            "plan",
            plan={"status": "error", "error": {"type": "internal", "message": repr(exc)}},
            durations=durations,
            implementer=implementer_agent, reviewers=reviewer_agents,
            reason=f"{type(exc).__name__}: {exc}",
        )
    durations["plan"] = round(time.monotonic() - t0, 3)
    log.info(
        "delegate_implementation: stage=plan agent=%s status=%s dur=%.2fs",
        planner_agent, plan_result.get("status"), durations["plan"],
    )
    if plan_result.get("status") != "success":
        return _error_shape("plan", plan=plan_result, durations=durations,
                            implementer=implementer_agent, reviewers=reviewer_agents)

    # parse_error guard: empty raw_response → fail fast (don't waste implement_timeout).
    if plan_result.get("parse_error"):
        raw = (plan_result.get("raw_response") or "").strip()
        if not raw:
            log.warning(
                "delegate_implementation: planner parse_error with empty raw_response",
            )
            return _error_shape(
                "plan", plan=plan_result, durations=durations,
                implementer=implementer_agent, reviewers=reviewer_agents,
                reason="parser_failed_no_raw_output",
            )
        plan_text = raw
    else:
        plan_text = render_plan_to_markdown(plan_result)

    # ---- Stage 2: implement (wrapped) ----
    t0 = time.monotonic()
    try:
        impl_result = await _implement_impl(
            agent=implementer_agent,
            plan=plan_text,
            base_path=base_path,
            constraints=constraints,
            timeout_seconds=implement_timeout,
        )
    except Exception as exc:  # noqa: BLE001
        log.exception("delegate_implementation: implement raised")
        impl_result = {
            "status": "error",
            "agent": implementer_agent,
            "error": {"type": "internal", "message": repr(exc)},
        }
    durations["implement"] = round(time.monotonic() - t0, 3)
    log.info(
        "delegate_implementation: stage=implement agent=%s status=%s dur=%.2fs",
        implementer_agent, impl_result.get("status"), durations["implement"],
    )

    # ---- Stage 3: review (best-effort even if implement failed) ----
    payload = extract_review_payload(impl_result, base_path=base_path)
    review_results: dict[str, Any]
    if not reviewer_agents:
        review_results = {"status": "skipped", "reason": "explicit_empty_reviewers"}
        durations["review"] = 0.0
    elif not payload.has_changes:
        review_results = {"status": "skipped", "reason": "no_changes_detected"}
        durations["review"] = 0.0
    else:
        t0 = time.monotonic()
        try:
            if payload.diff_text:
                review_results = await _diff_review_impl(
                    agents=reviewer_agents,
                    diff_text=payload.diff_text,
                    timeout_seconds=review_timeout,
                )
                review_results["mode"] = "diff_review"
            else:
                # codereview reads files relative to its own cwd, but `implement`
                # reports paths relative to base_path. Resolve to absolute so the
                # fallback can actually open them.
                resolved = _resolve_paths(payload.modified_files, base_path)
                review_results = await _codereview_impl(
                    agents=reviewer_agents,
                    files=resolved,
                    timeout_seconds=review_timeout,
                )
                review_results["mode"] = "codereview"
        except Exception as exc:  # noqa: BLE001
            log.exception("delegate_implementation: review raised")
            review_results = {
                "status": "error",
                "error": {"type": "internal", "message": repr(exc)},
                "mode": "diff_review" if payload.diff_text else "codereview",
            }
        durations["review"] = round(time.monotonic() - t0, 3)
        log.info(
            "delegate_implementation: stage=review mode=%s status=%s dur=%.2fs",
            review_results.get("mode"), review_results.get("status"),
            durations["review"],
        )

    # ---- Status taxonomy ----
    overall = _compute_status(impl_result, review_results)
    stage_failed = "implement" if impl_result.get("status") != "success" else None

    return {
        "status": overall,
        "stage_failed": stage_failed,
        "plan": plan_result,
        "implementation": impl_result,
        "reviews": review_results,
        "metadata": {
            "duration_seconds_per_stage": durations,
            "implementer": implementer_agent,
            "reviewers": reviewer_agents,
        },
    }


def _compute_status(impl_result: dict[str, Any], reviews: dict[str, Any]) -> str:
    """Map stage outcomes to the IT-010 status taxonomy."""
    impl_ok = impl_result.get("status") == "success"
    if not impl_ok:
        return "partial_error"
    rev_status = reviews.get("status")
    if rev_status == "success":
        return "success"
    # partial / skipped / error from review → all partial_success because
    # implement landed cleanly.
    return "partial_success"


def _error_shape(
    stage: str,
    *,
    plan: dict[str, Any] | None = None,
    durations: dict[str, float],
    implementer: str,
    reviewers: list[str],
    reason: str | None = None,
) -> dict[str, Any]:
    """Standard error response when a stage fails before its successors run."""
    out: dict[str, Any] = {
        "status": "error",
        "stage_failed": stage,
        "plan": plan,
        "implementation": None,
        "reviews": None,
        "metadata": {
            "duration_seconds_per_stage": durations,
            "implementer": implementer,
            "reviewers": reviewers,
        },
    }
    if reason:
        out["reason"] = reason
    return out


def _err(type_: str, message: str) -> dict[str, Any]:
    return {"status": "error", "error": {"type": type_, "message": message}}


def _resolve_paths(files: list[str], base_path: str) -> list[str]:
    """Resolve relative ``files`` against ``base_path`` for the codereview fallback.

    Absolute paths are kept as-is so callers can pass either form.
    """
    from pathlib import Path

    base = Path(base_path)
    out: list[str] = []
    for f in files:
        p = Path(f)
        out.append(str(p if p.is_absolute() else (base / p)))
    return out
