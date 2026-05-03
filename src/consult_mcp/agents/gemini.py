"""Google Gemini CLI agent — wraps the ``gemini`` binary in non-interactive ``-p`` mode.

Reference: https://google-gemini.github.io/gemini-cli/docs/cli/headless.html

Notes:
- IT-001 base config: ``gemini -p`` (single-shot non-interactive).
- ``--yolo`` (web search / tool-use bypass) lives in IT-002 ``mutation_args`` and activates
  only for the ``implement`` tool. For pure consultation Gemini answers from training data.
- When Gemini hits an internal error (auth, quota, tool failure) it writes a structured
  ``{"error": {"code": ..., "message": ...}}`` JSON to stderr (sometimes mixed with stdout).
  The recovery hook surfaces that as ``"Gemini error: <message>"`` instead of raising.
"""

from __future__ import annotations

import json

from consult_mcp.agents.base import BaseCLIAgent


def _extract_gemini_error(combined: str) -> str | None:
    """Find a ``{"error": {...}}`` JSON object in mixed stderr/stdout text.

    Returns a human-readable error string or None if no parseable error block is found.
    """
    idx = combined.find("{")
    if idx == -1:
        return None
    try:
        payload = json.loads(combined[idx:])
    except json.JSONDecodeError:
        return None
    if not isinstance(payload, dict):
        return None
    err_block = payload.get("error")
    if not isinstance(err_block, dict):
        return None
    msg = err_block.get("message") or err_block.get("code") or "unknown"
    return f"Gemini error: {msg}"


class GeminiAgent(BaseCLIAgent):
    """Gemini CLI with structured-error recovery."""

    def _recover_from_error(self, returncode: int, stdout: str, stderr: str) -> str | None:
        combined = (stderr + "\n" + stdout).strip()
        if not combined:
            return None
        return _extract_gemini_error(combined)
