"""Smoke tests against real CLI binaries (E-01).

Run with:
    pytest -m smoke -v

These tests are skipped when the corresponding CLI is not in PATH. CI does NOT run them.
"""

from __future__ import annotations

import pytest

from consult_mcp import server
from consult_mcp.agents import AgentRegistry
from consult_mcp.personas import PersonaRegistry
from consult_mcp.tools.consult import consult
from consult_mcp.tools.consult_parallel import consult_parallel
from tests.conftest import cli_available


@pytest.fixture(autouse=True)
def real_registries(monkeypatch: pytest.MonkeyPatch) -> None:
    """Force fresh AgentRegistry + PersonaRegistry from disk (no per-test mocking)."""
    monkeypatch.setattr(AgentRegistry, "_instance", None)
    monkeypatch.setattr(PersonaRegistry, "_instance", None)
    monkeypatch.setattr(server, "_AGENTS", AgentRegistry.load(force=True))
    monkeypatch.setattr(server, "_PERSONAS", PersonaRegistry.load(force=True))


# ---- Unit-style guard: error path that doesn't need real CLI ----

async def test_unknown_agent_returns_error_without_cli() -> None:
    """No CLI required — validation rejects unknown agent name eagerly."""
    result = await consult(agent="this-cli-does-not-exist", prompt="x")
    assert result["status"] == "error"
    assert result["error"]["type"] == "unknown_agent"


# ---- Real-CLI smoke tests ----

@pytest.mark.smoke
async def test_at_least_one_real_agent_responds() -> None:
    """Consult-mcp infrastructure works end-to-end: at least one installed CLI succeeds.

    Per-agent failures are reported but do not fail the test (account/quota/model issues
    are environmental, not bugs in consult-mcp). Test fails only when zero CLIs answered
    successfully — that means the wrapper itself is broken.
    """
    available = [n for n in ("claude", "codex", "gemini") if cli_available(n)]
    if not available:
        pytest.skip("None of claude/codex/gemini are in PATH")

    succeeded: list[str] = []
    failures: list[str] = []
    for name in available:
        result = await consult(
            agent=name,
            prompt="Reply with just the digit: what is 2 plus 2?",
            timeout_seconds=120,
        )
        if result["status"] == "success" and result.get("response"):
            succeeded.append(name)
        else:
            failures.append(f"{name}: {result.get('error') or 'empty response'}")

    if failures:
        # Report per-agent failures as warnings via stderr; the test still passes if any succeeded.
        import sys
        print(f"\n[smoke] per-agent failures (non-fatal): {failures}", file=sys.stderr)

    assert succeeded, (
        f"All {len(available)} available CLIs failed — consult-mcp infrastructure is broken. "
        f"Failures: {failures}"
    )


@pytest.mark.smoke
async def test_consult_parallel_real_agents_when_at_least_two_available() -> None:
    """Fan-out to all installed CLIs; need ≥ 2 to make the test meaningful."""
    available = [n for n in ("claude", "codex", "gemini") if cli_available(n)]
    if len(available) < 2:
        pytest.skip(f"Need ≥ 2 CLIs in PATH for parallel smoke; have {available}")

    result = await consult_parallel(
        agents=available,
        prompt="Reply with just the digit: what is 2 plus 2?",
        timeout_seconds=120,
    )
    # Allow partial — one CLI hiccup shouldn't fail the whole smoke.
    assert result["status"] in ("success", "partial"), (
        f"Unexpected status {result['status']}: {result}"
    )
    assert result["summary"]["succeeded"] >= 1


@pytest.mark.smoke
async def test_persona_system_prompt_is_passed() -> None:
    """Persona system prompt is forwarded to the real CLI.

    Implementation detail check: we don't validate the LLM's output (would be flaky),
    just that the agent.run() received a non-empty system_prompt. The real consult
    flow already does this, so we just trigger it and rely on D-02 unit tests for
    behavioural correctness.
    """
    available = [n for n in ("claude", "codex", "gemini") if cli_available(n)]
    if not available:
        pytest.skip("No CLI in PATH")

    # Spy on the agent's .run to capture system_prompt.
    target = available[0]
    real_agent = server._AGENTS.get(target)
    captured: dict = {}
    real_run = real_agent.run

    async def spy_run(prompt: str, system_prompt=None, timeout=None):
        captured["system_prompt"] = system_prompt
        return await real_run(prompt=prompt, system_prompt=system_prompt, timeout=timeout)

    real_agent.run = spy_run  # type: ignore[method-assign]

    try:
        result = await consult(
            agent=target,
            prompt="Hi.",
            persona="architect",
            timeout_seconds=120,
        )
    finally:
        real_agent.run = real_run  # restore

    assert result["status"] == "success", f"call failed: {result}"
    assert captured.get("system_prompt"), "system_prompt was not forwarded to agent.run"
    assert "architect" in captured["system_prompt"].lower() or "design" in captured["system_prompt"].lower()
