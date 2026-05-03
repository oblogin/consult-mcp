"""Unit tests for ClaudeAgent, CodexAgent, GeminiAgent (B-02)."""

from __future__ import annotations

from consult_mcp.agents import (
    ClaudeAgent,
    CodexAgent,
    GeminiAgent,
)
from consult_mcp.agents.codex import _extract_assistant_text
from consult_mcp.agents.gemini import _extract_gemini_error

# ---- ClaudeAgent ----

def test_claude_build_command_injects_system_prompt() -> None:
    """ClaudeAgent.build_command appends --append-system-prompt when given."""
    agent = ClaudeAgent(name="claude", command=["claude"], internal_args=["--print"])
    cmd = agent._build_command(system_prompt="You are a reviewer.")
    assert cmd[0] == "claude"
    assert "--append-system-prompt" in cmd
    idx = cmd.index("--append-system-prompt")
    assert cmd[idx + 1] == "You are a reviewer."


def test_claude_build_command_no_system_prompt() -> None:
    """No --append-system-prompt when system_prompt is None or empty."""
    agent = ClaudeAgent(name="claude", command=["claude"], internal_args=["--print"])
    cmd_none = agent._build_command(system_prompt=None)
    assert "--append-system-prompt" not in cmd_none

    cmd_empty = agent._build_command(system_prompt="")
    assert "--append-system-prompt" not in cmd_empty


def test_claude_recovery_on_soft_failure() -> None:
    """Returncode 1 or 130 with non-empty stdout → recover and return content."""
    agent = ClaudeAgent(name="claude", command=["claude"])
    assert agent._recover_from_error(1, "useful output\n", "") == "useful output"
    assert agent._recover_from_error(130, "  with spaces  ", "") == "with spaces"


def test_claude_recovery_declines_when_no_stdout() -> None:
    """Empty stdout → recovery declines (returns None) → CLIAgentError propagates."""
    agent = ClaudeAgent(name="claude", command=["claude"])
    assert agent._recover_from_error(1, "", "stderr") is None
    assert agent._recover_from_error(1, "   ", "stderr") is None


def test_claude_recovery_declines_for_other_returncodes() -> None:
    """Returncodes other than 1/130 are NOT salvaged."""
    agent = ClaudeAgent(name="claude", command=["claude"])
    assert agent._recover_from_error(2, "stdout", "stderr") is None
    assert agent._recover_from_error(127, "stdout", "stderr") is None


# ---- CodexAgent — JSONL extraction ----

def test_codex_extract_simple_jsonl() -> None:
    """Single assistant message with text blocks → concatenated text."""
    stream = (
        '{"id":"x","role":"user","content":[{"type":"text","text":"prompt"}]}\n'
        '{"id":"y","role":"assistant","content":[{"type":"text","text":"hello"}]}\n'
    )
    assert _extract_assistant_text(stream) == "hello"


def test_codex_extract_last_assistant_wins() -> None:
    """When multiple assistant turns, last one wins (final answer)."""
    stream = (
        '{"role":"assistant","content":[{"type":"text","text":"thinking..."}]}\n'
        '{"role":"assistant","content":[{"type":"text","text":"final answer"}]}\n'
    )
    assert _extract_assistant_text(stream) == "final answer"


def test_codex_extract_multiple_text_blocks() -> None:
    """Multiple text blocks in one message are joined with newlines."""
    stream = (
        '{"role":"assistant","content":['
        '{"type":"text","text":"part 1"},'
        '{"type":"text","text":"part 2"}'
        ']}\n'
    )
    assert _extract_assistant_text(stream) == "part 1\npart 2"


def test_codex_extract_skips_non_text_blocks() -> None:
    """Tool-call / image blocks are ignored; only text is extracted."""
    stream = (
        '{"role":"assistant","content":['
        '{"type":"tool_use","name":"x"},'
        '{"type":"text","text":"the answer"}'
        ']}\n'
    )
    assert _extract_assistant_text(stream) == "the answer"


def test_codex_extract_empty_on_no_assistant() -> None:
    """No assistant role → empty string."""
    stream = '{"role":"user","content":[{"type":"text","text":"hi"}]}\n'
    assert _extract_assistant_text(stream) == ""


def test_codex_extract_skips_malformed_lines() -> None:
    """Malformed JSON lines are skipped, valid lines parsed."""
    stream = (
        "this is not json\n"
        '{"role":"assistant","content":[{"type":"text","text":"ok"}]}\n'
        "{broken json\n"
    )
    assert _extract_assistant_text(stream) == "ok"


def test_codex_parse_content_falls_back_to_stdout() -> None:
    """If JSONL parsing yields nothing, _parse_content returns stdout.strip()."""
    agent = CodexAgent(name="codex", command=["codex"])
    assert agent._parse_content("plain text answer", "") == "plain text answer"
    assert agent._parse_content("  whitespace  \n", "") == "whitespace"


def test_codex_recovery_extracts_partial_jsonl() -> None:
    """Recovery: even on non-zero exit, salvage assistant message from JSONL."""
    agent = CodexAgent(name="codex", command=["codex"])
    partial = (
        '{"role":"assistant","content":[{"type":"text","text":"recovered"}]}\n'
        "{interrupted...\n"
    )
    assert agent._recover_from_error(1, partial, "fatal error") == "recovered"


def test_codex_recovery_returns_none_when_nothing_to_salvage() -> None:
    """Empty / non-assistant output → recovery declines."""
    agent = CodexAgent(name="codex", command=["codex"])
    assert agent._recover_from_error(2, "", "stderr") is None
    assert agent._recover_from_error(2, '{"role":"system"}\n', "") is None


# ---- GeminiAgent — error JSON extraction ----

def test_gemini_extract_error_with_message() -> None:
    """Recognise {"error":{"message":"..."}} structure."""
    payload = '{"error":{"code":"PERMISSION_DENIED","message":"Quota exceeded"}}'
    assert _extract_gemini_error(payload) == "Gemini error: Quota exceeded"


def test_gemini_extract_error_falls_back_to_code() -> None:
    """No message → use code as fallback."""
    payload = '{"error":{"code":"INVALID_REQUEST"}}'
    assert _extract_gemini_error(payload) == "Gemini error: INVALID_REQUEST"


def test_gemini_extract_error_with_prologue() -> None:
    """Prologue text before the JSON object is tolerated."""
    payload = "Some preamble noise.\n{\"error\":{\"message\":\"bad auth\"}}"
    assert _extract_gemini_error(payload) == "Gemini error: bad auth"


def test_gemini_extract_returns_none_when_no_json() -> None:
    """Plain text without JSON → None."""
    assert _extract_gemini_error("just an error string\n") is None


def test_gemini_extract_returns_none_when_no_error_key() -> None:
    """Valid JSON without ``error`` key → None."""
    assert _extract_gemini_error('{"data":{"value":42}}') is None


def test_gemini_recover_on_error_payload() -> None:
    """Full _recover_from_error flow: stderr contains error JSON → recover with message."""
    agent = GeminiAgent(name="gemini", command=["gemini"])
    stderr = '{"error":{"message":"rate limited"}}'
    assert agent._recover_from_error(1, "", stderr) == "Gemini error: rate limited"


def test_gemini_recover_declines_on_unstructured_error() -> None:
    """No JSON in stderr → recovery declines, error propagates."""
    agent = GeminiAgent(name="gemini", command=["gemini"])
    assert agent._recover_from_error(1, "", "Network unreachable") is None


def test_gemini_recover_declines_on_empty_output() -> None:
    """Both streams empty → recovery declines."""
    agent = GeminiAgent(name="gemini", command=["gemini"])
    assert agent._recover_from_error(1, "", "") is None
    assert agent._recover_from_error(1, "  ", "  ") is None


# ---- exports ----

def test_agents_module_exports() -> None:
    """All three subclasses + base types accessible via consult_mcp.agents."""
    from consult_mcp import agents

    for name in ("AgentOutput", "BaseCLIAgent", "CLIAgentError",
                 "ClaudeAgent", "CodexAgent", "GeminiAgent"):
        assert hasattr(agents, name), f"missing export: {name}"
