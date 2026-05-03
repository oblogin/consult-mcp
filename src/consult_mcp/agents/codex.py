"""OpenAI Codex CLI agent — wraps the ``codex`` binary in non-interactive ``exec --json`` mode.

Reference: https://developers.openai.com/codex/noninteractive

Notes:
- IT-001 base config: ``codex exec --json`` (no sandbox bypass).
- ``--json`` produces a JSONL stream where each line is one event/message. We extract the
  last assistant message's text blocks as the canonical answer.
- Mutation flags (``--dangerously-bypass-approvals-and-sandbox``) live in IT-002
  ``mutation_args`` and activate only for the ``implement`` tool.
- Recovery hook tries to parse partial JSONL output even on non-zero exit — the run may
  have produced a valid assistant message before failing.
"""

from __future__ import annotations

import json

from consult_mcp.agents.base import BaseCLIAgent


def _extract_assistant_text(stdout: str) -> str:
    """Walk JSONL stream, return the last assistant message's concatenated text blocks.

    Supports two Codex CLI output schemas (the format changed in late 2026):

    * Legacy (role-keyed):
        ``{"role":"assistant","content":[{"type":"text","text":"..."}]}``
    * Current (item.completed events):
        ``{"type":"item.completed","item":{"type":"agent_message","text":"..."}}``

    Returns empty string if no parseable assistant message is found.
    """
    last_assistant: list[str] | None = None
    for line in stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(obj, dict):
            continue

        # Current format: {"type":"item.completed","item":{"type":"agent_message","text":...}}
        # Empty `text` is intentionally skipped: Codex sometimes emits an empty
        # follow-up agent_message after the real reply; preserving the earlier
        # non-empty payload is what the caller wants.
        if obj.get("type") == "item.completed":
            item = obj.get("item")
            if isinstance(item, dict) and item.get("type") == "agent_message":
                text = item.get("text")
                if isinstance(text, str) and text:
                    last_assistant = [text]
                    continue

        # Legacy format: {"role":"assistant","content":[...]}
        if obj.get("role") == "assistant":
            content = obj.get("content")
            text_parts: list[str] = []
            if isinstance(content, list):
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "text":
                        text = block.get("text")
                        if isinstance(text, str):
                            text_parts.append(text)
            elif isinstance(content, str):
                text_parts.append(content)
            if text_parts:
                last_assistant = text_parts

    if last_assistant:
        return "\n".join(last_assistant).strip()
    return ""


def _extract_codex_error(stdout: str) -> str | None:
    """Find a ``{"type": "error" | "turn.failed", ...}`` JSONL event in the stream.

    Codex CLI puts diagnostic failures (model unavailable, auth, etc.) into the JSONL
    stream rather than stderr; without this surfacing, callers see "exit 1" with
    empty stderr_excerpt and no clue what went wrong.

    Handles three observed shapes:
      * ``{"type":"error","message":"..."}``
      * ``{"type":"turn.failed","error":{"message":"..."}}``
      * ``{"type":"turn.failed","error":"unauthorized"}`` (string-shaped)
    """
    last_error: str | None = None
    for line in stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(obj, dict):
            continue
        kind = obj.get("type")
        if kind not in ("error", "turn.failed"):
            continue
        msg_field = obj.get("error") if kind == "turn.failed" else obj
        if isinstance(msg_field, dict):
            text = msg_field.get("message") or msg_field.get("detail")
            if isinstance(text, str) and text.strip():
                last_error = text.strip()
        elif isinstance(msg_field, str) and msg_field.strip():
            # turn.failed with a raw string error.
            last_error = msg_field.strip()
        elif isinstance(obj.get("message"), str) and obj["message"].strip():
            last_error = obj["message"].strip()
    if last_error:
        return f"Codex error: {last_error}"
    return None


class CodexAgent(BaseCLIAgent):
    """Codex CLI with JSONL parsing and partial-output recovery."""

    def _parse_content(self, stdout: str, stderr: str) -> str:
        parsed = _extract_assistant_text(stdout)
        if parsed:
            return parsed
        # Fallback: raw stdout. Codex may emit plain text if --json was misconfigured.
        return stdout.strip()

    def _recover_from_error(self, returncode: int, stdout: str, stderr: str) -> str | None:
        # Decline recovery if a structured error event is present anywhere in the
        # stream. Codex routinely emits an early `agent_message` ("I'll do X next…")
        # and then a `turn.failed` / `error` event (rate limit, auth, model error).
        # Returning the partial assistant text here would mask the failure as
        # success; instead, leave it for `_extract_error_message` to surface as
        # part of a CLIAgentError.
        if _extract_codex_error(stdout) is not None:
            return None
        parsed = _extract_assistant_text(stdout)
        if parsed:
            return parsed
        return None

    def _extract_error_message(self, returncode: int, stdout: str, stderr: str) -> str | None:
        return _extract_codex_error(stdout)
