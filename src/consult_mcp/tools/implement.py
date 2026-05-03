"""``implement`` MCP tool — delegate code-mutation to a CLI agent inside ``base_path``.

Pattern: 'Claude designs the plan → Codex implements it → Claude+Gemini review the code'.
Activates ``mutation_args`` (CLI permission/sandbox bypass flags) for the duration of
this single invocation; ``consult`` and ``consult_parallel`` remain read-only.
"""

from __future__ import annotations

import logging
import os
import time
from pathlib import Path

from consult_mcp import server as _server
from consult_mcp.agents.base import CLIAgentError
from consult_mcp.utils.diff_capture import DiffCapture

log = logging.getLogger("consult_mcp.tools.implement")


def _allowed_workspace_roots() -> list[Path]:
    """Parse ``CONSULT_MCP_ALLOWED_BASE`` (os.pathsep-separated) into resolved roots.

    Empty / unset → empty list (no allowlist enforcement, only logged warning).
    """
    raw = os.getenv("CONSULT_MCP_ALLOWED_BASE", "").strip()
    if not raw:
        return []
    roots: list[Path] = []
    for part in raw.split(os.pathsep):
        p = part.strip()
        if not p:
            continue
        try:
            roots.append(Path(p).resolve(strict=False))
        except OSError:
            log.warning("CONSULT_MCP_ALLOWED_BASE entry %r is not resolvable; skipping", p)
    return roots


def _is_within(child: Path, roots: list[Path]) -> bool:
    """True iff ``child`` (resolved) is one of, or under, any of ``roots``."""
    for root in roots:
        try:
            child.relative_to(root)
            return True
        except ValueError:
            continue
    return False


def _build_prompt(plan: str, constraints: str) -> str:
    constraints_section = (
        f"\n## Constraints\n{constraints.strip()}\n" if constraints.strip() else ""
    )
    return (
        "## Plan\n"
        f"{plan}\n"
        f"{constraints_section}"
        "\n## Task\nImplement the plan in the current working directory. Modify or create "
        "files as needed. When done, provide a brief summary of what you changed."
    )


@_server.mcp.tool()
async def implement(
    agent: str,
    plan: str,
    base_path: str,
    constraints: str = "",
    timeout_seconds: float = 600.0,
) -> dict:
    """Delegate implementation to a CLI agent that can edit files in ``base_path``.

    Use cases:
      - 'Claude designs → Codex implements → Claude+Gemini review' workflow
      - Apply a refactor proposal across files without manual edits
      - Hand off boilerplate work to a different model

    Activates the agent's mutation flags (e.g. ``--permission-mode acceptEdits`` for
    Claude). The tool returns a diff of files the agent created/modified/deleted.

    ``base_path`` MUST be an absolute path. A relative path is resolved against the
    MCP server process's cwd (NOT the calling user's terminal cwd), which is rarely
    what the caller intends and may land in an unexpected directory.

    If ``base_path`` is a git repo: full unified diff is returned.
    If not: only the list of changed files (mtime-detected, no diff text).
    """
    if _server._AGENTS is None or _server._PERSONAS is None:
        return {
            "status": "error",
            "error": {
                "type": "server_not_initialized",
                "message": "Agent/persona registries not loaded.",
            },
        }

    if agent not in _server._AGENTS.names():
        return {
            "status": "error",
            "error": {
                "type": "unknown_agent",
                "message": f"Unknown agent {agent!r}. Available: {_server._AGENTS.names()}",
            },
        }

    if not plan.strip():
        return {
            "status": "error",
            "error": {"type": "empty_input", "message": "plan required"},
        }

    base = Path(base_path)
    if not base.is_absolute():
        return {
            "status": "error",
            "error": {
                "type": "base_path_not_absolute",
                "message": (
                    f"base_path {base_path!r} is relative. implement() requires an "
                    "absolute path so the mutation target is unambiguous; relative "
                    "paths are resolved against the MCP server's cwd, not the caller's."
                ),
            },
        }
    if not base.exists():
        return {
            "status": "error",
            "error": {"type": "base_path_not_found", "message": f"{base_path} does not exist"},
        }
    if not base.is_dir():
        return {
            "status": "error",
            "error": {"type": "base_path_not_dir", "message": f"{base_path} is not a directory"},
        }
    # Canonicalize to neutralise '..', symlinks, and case quirks before any allowlist check.
    base = base.resolve(strict=True)

    allowed_roots = _allowed_workspace_roots()
    if allowed_roots:
        if not _is_within(base, allowed_roots):
            return {
                "status": "error",
                "error": {
                    "type": "base_path_forbidden",
                    "message": (
                        f"{base} is not within any CONSULT_MCP_ALLOWED_BASE root. "
                        "Mutation is blocked for safety."
                    ),
                },
            }
    elif os.getenv("CONSULT_MCP_ALLOW_UNRESTRICTED_BASE", "").strip().lower() in (
        "1", "true", "yes",
    ):
        # Operator has explicitly opted in to running implement without an allowlist.
        log.warning(
            "implement: running without workspace allowlist (opt-in via "
            "CONSULT_MCP_ALLOW_UNRESTRICTED_BASE) — agent will mutate %s",
            base,
        )
    else:
        return {
            "status": "error",
            "error": {
                "type": "base_path_unconfigured",
                "message": (
                    "Mutation tool 'implement' requires either CONSULT_MCP_ALLOWED_BASE "
                    "(pathsep-separated allowlist of permitted root directories) OR an "
                    "explicit CONSULT_MCP_ALLOW_UNRESTRICTED_BASE=1 opt-in. Refusing to "
                    "run an unsandboxed mutation agent without one."
                ),
            },
        }

    try:
        capture = DiffCapture(base)
    except ValueError as exc:
        return {
            "status": "error",
            "error": {"type": "base_path_not_dir", "message": str(exc)},
        }

    log.info(
        "implement: agent=%s base_path=%s mode=%s plan_len=%d",
        agent, capture.base_path, capture.mode, len(plan),
    )

    baseline = await capture.baseline()
    prompt = _build_prompt(plan, constraints)

    start = time.monotonic()
    try:
        out = await _server._AGENTS.get(agent).run(
            prompt=prompt,
            system_prompt=None,
            timeout=timeout_seconds,
            cwd=str(capture.base_path),
            allow_mutations=True,
        )
    except CLIAgentError as exc:
        # Agent failed mid-run — still try to capture whatever it managed to change.
        # Diff capture itself can fail (git repo went away, IO error); never let that
        # mask the original CLI error.
        try:
            partial_diff = await capture.diff(baseline)
        except Exception as diff_exc:  # noqa: BLE001 — diff is best-effort on error path
            log.warning("partial_diff capture failed after CLI error: %s", diff_exc)
            partial_diff = {"mode": capture.mode, "error": str(diff_exc)}
        return {
            "status": "error",
            "agent": agent,
            "error": {
                "type": exc.kind,
                "message": str(exc),
                "returncode": exc.returncode,
                "stderr_excerpt": (exc.stderr or "")[:500],
            },
            "partial_diff": partial_diff,
            "metadata": {
                "duration_seconds": round(time.monotonic() - start, 3),
                "mode": capture.mode,
            },
        }
    except Exception as exc:  # noqa: BLE001 — last-resort guard
        log.exception("Unexpected error in implement")
        return {
            "status": "error",
            "agent": agent,
            "error": {"type": "internal", "message": str(exc)},
        }

    diff = await capture.diff(baseline)
    response: dict = {
        "status": "success",
        "agent": agent,
        "response": out.content,
        "mode": diff["mode"],
        "files_modified": diff["files_modified"],
        "files_created": diff["files_created"],
        "files_deleted": diff["files_deleted"],
        "metadata": {
            "duration_seconds": round(out.duration_seconds, 3),
            "returncode": out.returncode,
        },
    }
    if diff["mode"] == "git":
        response["diff"] = {
            "text": diff["diff_text"],
            "stat": diff["diff_stat"],
            "truncated": diff["diff_text_truncated"],
        }
        if "diff_text_full_path" in diff:
            response["diff"]["full_path"] = diff["diff_text_full_path"]
    return response


# Internal alias used by ``delegate_implementation`` (IT-010). See planner.py
# for the rationale — ``@mcp.tool()`` is registration only, no wrapper.
_implement_impl = implement
