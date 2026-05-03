"""Tests for IT-008 streaming primitives.

Covers:
- `ProgressBridge` (A-02) — happy path, ctx=None no-op, disabled-after-failure
- `run_debate_loop` progress_callback (A-01) — emits after each turn,
  callback exceptions sandboxed
- `debate_run` (B-01) — return-contract taxonomy success / cancelled / failed
- `council` ctx + council_id (B-02) — 3 progress events, cancel-between-stages
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from consult_mcp import server
from consult_mcp.agents.base import AgentOutput, CLIAgentError
from consult_mcp.debate.archive import Archive
from consult_mcp.debate.loop import run_debate_loop
from consult_mcp.debate.state import (
    CancellationRegistry,
    DebateState,
    DebateStore,
)
from consult_mcp.tools._streaming import ProgressBridge
from consult_mcp.tools.council import council
from consult_mcp.tools.debate_run import debate_run

# ---------------------------------------------------------------------------
# Fixtures (mirror existing test_tool_debate.py setup)
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def fresh_singletons(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(DebateStore, "_instance", None)
    monkeypatch.setattr(CancellationRegistry, "_instance", None)
    monkeypatch.setattr(Archive, "_instance", None)
    Archive.get(tmp_path / "archive.db")


@pytest.fixture
def mock_agents(monkeypatch: pytest.MonkeyPatch) -> dict:
    fake_persona = MagicMock()
    fake_persona.name = "default"
    fake_persona.system_prompt = "You are helpful."
    fake_personas = MagicMock()
    fake_personas.get = MagicMock(return_value=fake_persona)
    fake_personas.names = MagicMock(return_value=["default"])

    instances: dict[str, MagicMock] = {}
    for name in ("claude", "codex", "gemini"):
        a = MagicMock()
        a.run = AsyncMock(return_value=AgentOutput(
            content=f"resp from {name}", returncode=0, stdout="", stderr="",
            duration_seconds=0.01, sanitized_command=[name],
        ))
        instances[name] = a

    fake_agents = MagicMock()
    fake_agents.names = MagicMock(return_value=["claude", "codex", "gemini"])
    fake_agents.get = MagicMock(side_effect=lambda n: instances[n])

    monkeypatch.setattr(server, "_AGENTS", fake_agents)
    monkeypatch.setattr(server, "_PERSONAS", fake_personas)
    return {"instances": instances}


def _make_state(**overrides) -> DebateState:
    base = {
        "id": "d-test",
        "agents": ["claude", "codex"],
        "topic": "x",
        "persona": "default",
        "max_turns": 2,
        "history_window": 4,
        "terminator_spec": "any",
        "timeout_seconds_per_turn": 10.0,
        "started_at": datetime.now(timezone.utc),
    }
    base.update(overrides)
    return DebateState(**base)


# ---------------------------------------------------------------------------
# ProgressBridge (A-02)
# ---------------------------------------------------------------------------


async def test_bridge_with_none_ctx_is_disabled() -> None:
    bridge = ProgressBridge(None)
    assert bridge.disabled
    # Calling on a disabled bridge is a no-op (does not raise).
    await bridge.report(1, 3, "noop")


async def test_bridge_emits_progress_and_info() -> None:
    ctx = MagicMock()
    ctx.report_progress = AsyncMock()
    ctx.info = AsyncMock()

    bridge = ProgressBridge(ctx)
    await bridge.report(1, 3, "stage 1")
    await bridge.report(2, 3, "stage 2")

    assert ctx.report_progress.call_count == 2
    assert ctx.info.call_count == 2
    assert not bridge.disabled


async def test_bridge_disables_after_first_failure() -> None:
    ctx = MagicMock()
    ctx.report_progress = AsyncMock(side_effect=BrokenPipeError("client gone"))
    ctx.info = AsyncMock()

    bridge = ProgressBridge(ctx)
    await bridge.report(1, 3, "first")
    assert bridge.disabled, "first failure should disable bridge"

    # Subsequent calls short-circuit — must not invoke ctx again.
    ctx.report_progress.reset_mock()
    await bridge.report(2, 3, "second")
    assert ctx.report_progress.call_count == 0


async def test_bridge_callable_protocol() -> None:
    ctx = MagicMock()
    ctx.report_progress = AsyncMock()
    ctx.info = AsyncMock()
    bridge = ProgressBridge(ctx)
    # Acts as the loop.ProgressCallback signature.
    await bridge(1, 3, "msg")
    ctx.report_progress.assert_awaited_once_with(progress=1, total=3, message="msg")


# ---------------------------------------------------------------------------
# run_debate_loop progress_callback (A-01)
# ---------------------------------------------------------------------------


async def test_loop_calls_progress_callback_after_each_turn(mock_agents: dict) -> None:
    state = _make_state()
    await DebateStore.get().add(state)

    captured: list[tuple[int, int, str]] = []

    async def cb(progress: int, total: int, message: str) -> None:
        captured.append((progress, total, message))

    await run_debate_loop(state, progress_callback=cb)

    # 2 turns × max_turns=2 → 2 emits (one per turn)
    assert len(captured) == 2
    assert captured[0][0] == 1 and captured[0][1] == 2
    assert captured[1][0] == 2 and captured[1][1] == 2


async def test_loop_sandboxes_callback_exceptions(mock_agents: dict) -> None:
    state = _make_state()
    await DebateStore.get().add(state)

    async def bad_cb(progress: int, total: int, message: str) -> None:
        raise RuntimeError("oops")

    # Loop must finish despite callback raising every time.
    await run_debate_loop(state, progress_callback=bad_cb)
    assert state.state in ("completed", "error")
    assert len(state.transcript) >= 1


async def test_loop_no_callback_is_backward_compatible(mock_agents: dict) -> None:
    state = _make_state()
    await DebateStore.get().add(state)
    # Legacy behaviour: just call without progress_callback.
    await run_debate_loop(state)
    assert state.state in ("completed", "error")


# ---------------------------------------------------------------------------
# debate_run return contract (B-01 + C-01)
# ---------------------------------------------------------------------------


async def test_debate_run_success_shape(mock_agents: dict) -> None:
    result = await debate_run(agents=["claude", "codex"], topic="x", max_turns=2)
    assert result["status"] == "success"
    assert result["debate_id"]
    assert "transcript" in result
    assert len(result["transcript"]) >= 1
    assert "partial" not in result


async def test_debate_run_cancelled_shape(mock_agents: dict) -> None:
    """An external cancel between turns yields the cancelled shape."""

    instances = mock_agents["instances"]
    # Synchronization: turn N≥2 waits on a release event the test sets only
    # AFTER calling request_cancel. The loop's post-turn cancel check then
    # picks it up deterministically — no sleep races.
    release = asyncio.Event()
    call_count = {"claude": 0, "codex": 0}

    async def make_run(name: str):
        async def runner(*a, **kw):
            call_count[name] += 1
            if call_count[name] >= 2:
                await release.wait()
            return AgentOutput(
                content=f"resp {name}", returncode=0, stdout="", stderr="",
                duration_seconds=0.01, sanitized_command=[name],
            )
        return runner

    instances["claude"].run.side_effect = await make_run("claude")
    instances["codex"].run.side_effect = await make_run("codex")

    task = asyncio.create_task(debate_run(
        agents=["claude", "codex"], topic="x", max_turns=4,
    ))
    # Spin until at least one turn has started, so the debate is registered.
    for _ in range(50):
        actives = await DebateStore.get().all(active_only=True)
        if actives and (call_count["claude"] + call_count["codex"]) >= 1:
            break
        await asyncio.sleep(0.01)
    actives = await DebateStore.get().all(active_only=True)
    assert actives, "expected an active debate to cancel"
    debate_id = actives[0].id

    await CancellationRegistry.get().request_cancel(debate_id)
    release.set()  # let any pending turn finish — cancel will be observed next
    result = await task

    assert result["status"] == "cancelled"
    assert result.get("partial") is True
    assert result["terminated_by"] == "cancel"


async def test_debate_run_failed_shape_when_all_agents_die(mock_agents: dict) -> None:
    """If every agent raises a non-transient error, all slots go down → failed."""
    instances = mock_agents["instances"]
    err = CLIAgentError(
        "boom", kind=CLIAgentError.KIND_NOT_FOUND, returncode=None, stderr=None,
    )
    instances["claude"].run.side_effect = err
    instances["codex"].run.side_effect = err

    result = await debate_run(agents=["claude", "codex"], topic="x", max_turns=3)
    assert result["status"] == "failed"
    assert result.get("partial") is True
    assert result["terminated_by"] == "all_slots_down"


async def test_debate_run_validates_inputs(mock_agents: dict) -> None:
    bad = await debate_run(agents=["claude"], topic="x")
    assert bad["status"] == "error"
    assert bad["error"]["type"] == "invalid_agents_count"


# ---------------------------------------------------------------------------
# council with ctx + council_id (B-02)
# ---------------------------------------------------------------------------


async def test_council_emits_three_progress_events(mock_agents: dict) -> None:
    ctx = MagicMock()
    ctx.report_progress = AsyncMock()
    ctx.info = AsyncMock()

    result = await council(
        agents=["claude", "codex"], question="best approach?", ctx=ctx,
    )
    assert result["status"] in ("success", "partial")
    # Three progress notifications: stage 1, 2, 3.
    assert ctx.report_progress.call_count == 3
    progresses = [c.kwargs["progress"] for c in ctx.report_progress.call_args_list]
    assert progresses == [1, 2, 3]


async def test_council_backward_compat_without_ctx(mock_agents: dict) -> None:
    """Council without ctx still works exactly like before."""
    result = await council(agents=["claude", "codex"], question="hi")
    assert result["status"] in ("success", "partial")
    assert "council_id" in result  # always populated now
    assert "stage1" in result and "stage2" in result and "stage3" in result


async def test_council_cancel_between_stages(
    mock_agents: dict,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Cancel between Stage 1 and Stage 2 → cancelled shape with stage1 preserved.

    Council snapshots the cancellation counter at start; cancel only registers
    if the counter advances *after* that snapshot. We inject the cancel via a
    `run_parallel` wrapper that fires it once Stage 1 has returned.
    """
    from consult_mcp.tools import council as council_mod

    council_id = "test-council-cancel"
    real_run_parallel = council_mod.run_parallel
    call_count = {"n": 0}

    async def cancel_after_stage1(*a, **kw):
        call_count["n"] += 1
        result = await real_run_parallel(*a, **kw)
        if call_count["n"] == 1:
            await CancellationRegistry.get().request_cancel(council_id)
        return result

    monkeypatch.setattr(council_mod, "run_parallel", cancel_after_stage1)

    result = await council(
        agents=["claude", "codex"], question="cancel-test", council_id=council_id,
    )

    assert result["status"] == "cancelled"
    assert result["council_id"] == council_id
    assert result.get("partial") is True
    assert result["stage_failed"] in ("stage_2", "stage_3")
    # Stage 1 results must be preserved.
    assert "stage1" in result
