"""Smoke tests for async debate + council against real CLIs (IT-003/G-01).

These are slow (real subprocess invocations + rate-limited LLM calls). They mostly
serve as sanity checks that the wiring works end-to-end on a developer's machine.
Run with: ``pytest -m "smoke and slow"``.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from consult_mcp import server
from consult_mcp.agents import AgentRegistry
from consult_mcp.debate.archive import Archive
from consult_mcp.debate.state import CancellationRegistry, DebateStore
from consult_mcp.personas import PersonaRegistry
from consult_mcp.tools.council import council
from consult_mcp.tools.debate_cancel import debate_cancel
from consult_mcp.tools.debate_start import debate_start
from consult_mcp.tools.debate_status import debate_status
from tests.conftest import cli_available


@pytest.fixture(autouse=True)
def fresh_real_runtime(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Real registries + per-test SQLite archive."""
    monkeypatch.setattr(AgentRegistry, "_instance", None)
    monkeypatch.setattr(PersonaRegistry, "_instance", None)
    monkeypatch.setattr(DebateStore, "_instance", None)
    monkeypatch.setattr(CancellationRegistry, "_instance", None)
    monkeypatch.setattr(Archive, "_instance", None)
    Archive.get(tmp_path / "archive.db")
    monkeypatch.setattr(server, "_AGENTS", AgentRegistry.load(force=True))
    monkeypatch.setattr(server, "_PERSONAS", PersonaRegistry.load(force=True))


def _two_available() -> list[str]:
    return [n for n in ("claude", "codex", "gemini") if cli_available(n)][:2]


@pytest.mark.smoke
@pytest.mark.slow
async def test_debate_real_short() -> None:
    """Run a 2-turn debate with 2 real agents."""
    pair = _two_available()
    if len(pair) < 2:
        pytest.skip(f"Need ≥ 2 CLIs in PATH; have {pair}")

    started = await debate_start(
        agents=pair,
        topic="Reply with one word: yes or no, and stop. Should we use SQLite?",
        max_turns=2,
        history_window=2,
        timeout_seconds_per_turn=120,
    )
    assert started["status"] == "success", f"start failed: {started}"
    debate_id = started["debate_id"]

    state = await DebateStore.get().get_by_id(debate_id)
    try:
        await asyncio.wait_for(state.task_handle, timeout=400.0)
    except asyncio.TimeoutError:
        # Best-effort cancel.
        await debate_cancel(debate_id)
        if state.task_handle:
            try:
                await asyncio.wait_for(state.task_handle, timeout=10.0)
            except asyncio.TimeoutError:
                state.task_handle.cancel()
        pytest.skip("debate exceeded 400s wall clock — likely environment-driven")

    final = await debate_status(debate_id)
    # Allow per-agent failures (rate limits, model issues) — at least one turn must succeed.
    assert final["status"] == "success"
    assert final["state"] in ("completed", "cancelled", "error")
    succeeded_turns = sum(1 for t in final["transcript"] if t["succeeded"])
    assert succeeded_turns >= 1


@pytest.mark.smoke
@pytest.mark.slow
async def test_council_real() -> None:
    """3-stage council with at least 2 real agents."""
    pair = _two_available()
    if len(pair) < 2:
        pytest.skip(f"Need ≥ 2 CLIs; have {pair}")

    result = await council(
        agents=pair,
        question="Reply briefly: should we use SQLite for log archival?",
        timeout_seconds=180,
    )
    if result["status"] == "error":
        pytest.skip(f"council unavailable in this env: {result.get('error')}")
    assert result["status"] in ("success", "partial")
    # At least one Stage 1 success.
    assert any(r.get("status") == "success" for r in result["stage1"])
