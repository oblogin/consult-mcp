"""``diff_review`` MCP tool — review a git diff for risks/regressions (IT-004/B-02).

Variant of ``codereview`` specialized for git diff text. Differs in:
  - Input: either ``diff_text`` (raw) or ``git_ref`` + ``cwd`` (loaded via git CLI).
  - Prompt focus: regressions, breaking changes, risky-looking edits — not general
    quality review.
"""

from __future__ import annotations

import logging
import time

from consult_mcp import server as _server
from consult_mcp.tools._common import (
    overall_status,
    parallel_summary,
    run_parallel,
)
from consult_mcp.utils.git_loader import load_diff_from_git

log = logging.getLogger("consult_mcp.tools.diff_review")


def _build_prompt(diff_text: str, focus: str) -> str:
    focus_text = focus.strip() or "risks, regressions, breaking changes"
    return (
        "# Git diff review\n\n"
        f"Focus: {focus_text}\n\n"
        "## Diff\n```diff\n"
        f"{diff_text}\n"
        "```\n\n"
        "## Task\nIdentify risks, regressions, breaking changes. Severity-tag findings "
        "(CRITICAL/HIGH/MEDIUM/LOW). Return the JSON shape requested by your reviewer "
        "persona — no prose outside the JSON object."
    )


@_server.mcp.tool()
async def diff_review(
    agents: list[str],
    diff_text: str | None = None,
    git_ref: str | None = None,
    cwd: str | None = None,
    focus: str = "",
    timeout_seconds: float | None = None,
) -> dict:
    """Review a git diff for risks, regressions, and breaking changes.

    Pass either ``diff_text`` (raw unified diff) OR ``git_ref`` + ``cwd``
    (the tool runs ``git diff <ref>`` in ``cwd`` for you). Mutually exclusive.

    Use cases:
      - Pre-merge sanity check on a PR's diff
      - Spot accidental breaking changes when refactoring
      - Cross-validate a branch against multiple reviewer agents
    """
    if _server._AGENTS is None or _server._PERSONAS is None:
        return _err("server_not_initialized", "Agent/persona registries not loaded.")

    if not agents:
        return _err("empty_input", "agents[] required")

    has_text = diff_text is not None
    has_ref = git_ref is not None
    if not has_text and not has_ref:
        return _err("missing_input", "either diff_text or git_ref required")
    if has_text and has_ref:
        return _err("mutually_exclusive", "pass diff_text OR git_ref, not both")

    if has_ref and not cwd:
        return _err("missing_cwd", "git_ref requires cwd to know where to run git diff")

    if has_ref:
        try:
            diff_text = await load_diff_from_git(git_ref, cwd)
        except RuntimeError as exc:
            return _err("git_error", str(exc))

    if not diff_text or not diff_text.strip():
        return {
            "status": "success",
            "summary": "No changes",
            "reviews": [],
            "summary_metrics": {
                "total": 0, "succeeded": 0, "failed": 0,
                "wall_time_seconds": 0.0, "max_duration_seconds": 0.0,
            },
        }

    prompt = _build_prompt(diff_text, focus)
    log.info(
        "diff_review: agents=%s source=%s diff_size=%d focus=%r",
        agents,
        "git_ref" if has_ref else "diff_text",
        len(diff_text),
        focus or "(default)",
    )

    start = time.monotonic()
    results = await run_parallel(
        agents, prompt, persona_name="reviewer", timeout=timeout_seconds,
    )
    wall = time.monotonic() - start

    return {
        "status": overall_status(results),
        "reviews": results,
        "summary_metrics": parallel_summary(results, wall),
    }


def _err(type_: str, message: str) -> dict:
    return {"status": "error", "error": {"type": type_, "message": message}}


# Internal alias used by ``delegate_implementation`` (IT-010).
_diff_review_impl = diff_review
