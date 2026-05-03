"""``codereview`` MCP tool — cross-agent code review with structured findings."""

from __future__ import annotations

import json
import logging
import re
import time

from consult_mcp import server as _server
from consult_mcp.tools._common import (
    load_files_into_prompt,
    overall_status,
    parallel_summary,
    run_parallel,
)

log = logging.getLogger("consult_mcp.tools.codereview")

CANONICAL_SEVERITIES = {"critical", "high", "medium", "low", "info"}

# Fenced JSON block: ```json ... ``` (case-insensitive language tag).
_FENCED_JSON_RE = re.compile(r"```(?:json)?\s*\n(.*?)\n```", re.DOTALL | re.IGNORECASE)
# Bracket-level scan starting from first '{' — used when fence is absent.
_INLINE_BRACE_START = "{"
# Severity-tagged inline lines: [HIGH] foo / [SEVERE] bar / **severity:** ...
_REGEX_FALLBACK_SEVERITY_LINE = re.compile(
    r"^\s*(?:\[(?P<bracket>[A-Za-z]+)\]|(?:\*\*)?severity:?\s*(?P<inline>[A-Za-z]+))",
    re.IGNORECASE,
)


def _build_prompt(file_content: str, focus: str) -> str:
    focus_text = focus.strip() or "general quality and bugs"
    return (
        "# Code review request\n\n"
        f"Focus: {focus_text}\n\n"
        "## Files\n\n"
        f"{file_content}\n\n"
        "## Task\nReview the above files and respond with severity-tagged findings."
    )


def _normalize_severity(value: object) -> str:
    """Map any severity string to the canonical 5-level set; unknowns become 'info'."""
    if isinstance(value, str):
        v = value.strip().lower()
        if v in CANONICAL_SEVERITIES:
            return v
    return "info"


def _extract_first_json_object(text: str) -> str | None:
    """Find a top-level JSON object in text and return its raw substring.

    Strategy:
      1. Try ```json ... ``` fenced block.
      2. Otherwise, locate the first ``{`` and balance braces respecting strings.
    """
    fence = _FENCED_JSON_RE.search(text)
    if fence:
        return fence.group(1).strip()

    start = text.find(_INLINE_BRACE_START)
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


def _parse_strict_json_findings(raw: str) -> dict | None:
    """Try strict JSON parse and validate the {summary, findings[]} shape."""
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    findings_in = data.get("findings")
    if not isinstance(findings_in, list):
        return None
    findings: list[dict] = []
    for entry in findings_in:
        if not isinstance(entry, dict):
            continue
        description = entry.get("description")
        if not isinstance(description, str) or not description.strip():
            continue
        normalized = {
            "severity": _normalize_severity(entry.get("severity")),
            "description": description.strip(),
        }
        for opt_key in ("title", "location"):
            v = entry.get(opt_key)
            if isinstance(v, str) and v.strip():
                normalized[opt_key] = v.strip()
        findings.append(normalized)
    summary = data.get("summary")
    return {
        "summary": summary.strip() if isinstance(summary, str) else "",
        "findings": findings,
    }


def _parse_regex_fallback(text: str) -> dict | None:
    """Best-effort fallback when the agent didn't return JSON."""
    findings: list[dict] = []
    for line in text.splitlines():
        m = _REGEX_FALLBACK_SEVERITY_LINE.match(line)
        if not m:
            continue
        sev = m.group("bracket") or m.group("inline") or ""
        description = line.strip()
        if not description:
            continue
        findings.append({
            "severity": _normalize_severity(sev),
            "description": description,
        })
    if not findings:
        return None
    return {"summary": "", "findings": findings}


def parse_findings(text: str) -> dict | None:
    """Parse an agent's review response into ``{summary, findings: [...]}``.

    Returns ``None`` when neither JSON parse nor the regex fallback finds anything.
    """
    if not isinstance(text, str) or not text.strip():
        return None

    candidate = _extract_first_json_object(text)
    if candidate is not None:
        parsed = _parse_strict_json_findings(candidate)
        if parsed is not None and parsed["findings"]:
            return parsed
        # JSON found but findings list empty/malformed — keep the (possibly empty) summary.
        if parsed is not None:
            return parsed

    return _parse_regex_fallback(text)


@_server.mcp.tool()
async def codereview(
    agents: list[str],
    files: list[str],
    focus: str = "",
    timeout_seconds: float | None = None,
) -> dict:
    """Cross-agent code review.

    Pattern: 'Claude implemented → Codex and Gemini review the code'.
    Sends file contents to N agents in parallel with reviewer persona.
    Each agent's response is parsed into severity-tagged findings; raw text is
    preserved in ``response`` for any unparseable cases.

    Use cases:
      - Validate Claude's code via Codex + Gemini perspectives
      - Surface bugs / edge cases / security issues
      - Identify regressions before merging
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
    if not files:
        return {
            "status": "error",
            "error": {"type": "empty_input", "message": "files[] required"},
        }

    try:
        file_content = load_files_into_prompt(files)
    except FileNotFoundError as exc:
        return {
            "status": "error",
            "error": {"type": "file_not_found", "path": str(exc)},
        }
    except ValueError as exc:
        return {
            "status": "error",
            "error": {"type": str(exc), "message": str(exc)},
        }

    prompt = _build_prompt(file_content, focus)
    log.info(
        "codereview: agents=%s files=%d focus=%r prompt_len=%d",
        agents, len(files), focus or "(default)", len(prompt),
    )

    start = time.monotonic()
    results = await run_parallel(agents, prompt, persona_name="reviewer", timeout=timeout_seconds)
    wall = time.monotonic() - start

    for r in results:
        if r.get("status") != "success":
            r["findings"] = None
            continue
        parsed = parse_findings(r.get("response") or "")
        if parsed is None:
            r["findings"] = None
            r.setdefault("metadata", {})["findings_parse_error"] = True
        else:
            r["findings"] = parsed

    return {
        "status": overall_status(results),
        "reviews": results,
        "summary": parallel_summary(results, wall),
    }


# Internal alias used by ``delegate_implementation`` (IT-010).
_codereview_impl = codereview
