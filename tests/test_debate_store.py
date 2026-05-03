"""Unit tests for DebateStore + CancellationRegistry (IT-003/A-02 + A-03)."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from consult_mcp.debate.state import (
    CancellationRegistry,
    DebateState,
    DebateStore,
    new_debate_id,
)


@pytest.fixture(autouse=True)
def _fresh_singletons(monkeypatch: pytest.MonkeyPatch) -> None:
    """Each test sees fresh singletons — avoid cross-test pollution."""
    monkeypatch.setattr(DebateStore, "_instance", None)
    monkeypatch.setattr(CancellationRegistry, "_instance", None)


def _make_state(state: str = "pending", started_at: datetime | None = None) -> DebateState:
    return DebateState(
        id=new_debate_id(),
        agents=["claude", "codex"],
        topic="t",
        persona="default",
        max_turns=5,
        history_window=3,
        terminator_spec="any",
        timeout_seconds_per_turn=60.0,
        started_at=started_at or datetime.now(timezone.utc),
        state=state,
    )


# ---- DebateStore ----

async def test_store_get_returns_singleton() -> None:
    a = DebateStore.get()
    b = DebateStore.get()
    assert a is b


async def test_store_add_and_lookup() -> None:
    store = DebateStore.get()
    s = _make_state()
    await store.add(s)
    found = await store.get_by_id(s.id)
    assert found is s


async def test_store_get_unknown_returns_none() -> None:
    store = DebateStore.get()
    assert (await store.get_by_id("ghost")) is None


async def test_store_add_duplicate_raises() -> None:
    store = DebateStore.get()
    s = _make_state()
    await store.add(s)
    with pytest.raises(ValueError):
        await store.add(s)


async def test_store_remove_idempotent() -> None:
    store = DebateStore.get()
    s = _make_state()
    await store.add(s)
    await store.remove(s.id)
    await store.remove(s.id)  # second call must not raise
    assert (await store.get_by_id(s.id)) is None


async def test_store_remove_releases_cancellation_entry() -> None:
    """DebateStore.remove() must release the cancellation registry entry (memory leak fix)."""
    store = DebateStore.get()
    cancel = CancellationRegistry.get()
    s = _make_state()
    await store.add(s)
    await cancel.request_cancel(s.id)
    assert cancel._generations.get(s.id) == 1  # noqa: SLF001
    await store.remove(s.id)
    assert s.id not in cancel._generations  # noqa: SLF001


async def test_store_all_returns_everything() -> None:
    store = DebateStore.get()
    a, b, c = _make_state(), _make_state(state="completed"), _make_state(state="error")
    for s in (a, b, c):
        await store.add(s)
    items = await store.all()
    assert {s.id for s in items} == {a.id, b.id, c.id}


async def test_store_all_active_only_filters() -> None:
    store = DebateStore.get()
    pending = _make_state(state="pending")
    running = _make_state(state="running")
    completed = _make_state(state="completed")
    for s in (pending, running, completed):
        await store.add(s)
    actives = await store.all(active_only=True)
    assert {s.id for s in actives} == {pending.id, running.id}


async def test_store_cleanup_stale_marks_old_running_as_error() -> None:
    store = DebateStore.get()
    fresh = _make_state(state="running")
    old = _make_state(state="running",
                      started_at=datetime.now(timezone.utc) - timedelta(hours=2))
    await store.add(fresh)
    await store.add(old)
    affected = await store.cleanup_stale(max_age_seconds=3600.0)
    assert affected == 1
    refreshed_old = await store.get_by_id(old.id)
    assert refreshed_old.state == "error"
    assert refreshed_old.terminated_by == "stale"
    assert refreshed_old.finished_at is not None
    # Fresh debate is untouched.
    refreshed_fresh = await store.get_by_id(fresh.id)
    assert refreshed_fresh.state == "running"


async def test_store_cleanup_stale_does_not_touch_completed() -> None:
    """Already-finished debates are not 're-stale'd."""
    store = DebateStore.get()
    old_done = _make_state(state="completed",
                           started_at=datetime.now(timezone.utc) - timedelta(hours=2))
    await store.add(old_done)
    affected = await store.cleanup_stale(max_age_seconds=3600.0)
    assert affected == 0
    refreshed = await store.get_by_id(old_done.id)
    assert refreshed.state == "completed"
    assert refreshed.terminated_by is None


# ---- CancellationRegistry ----

async def test_cancel_snapshot_initialises_zero() -> None:
    reg = CancellationRegistry.get()
    assert reg.snapshot("x") == 0


async def test_cancel_request_advances_counter() -> None:
    reg = CancellationRegistry.get()
    snap = reg.snapshot("x")
    assert reg.is_cancelled_since("x", snap) is False
    await reg.request_cancel("x")
    assert reg.is_cancelled_since("x", snap) is True


async def test_cancel_concurrent_requests_count_correctly() -> None:
    reg = CancellationRegistry.get()
    reg.snapshot("x")  # init
    await asyncio.gather(*(reg.request_cancel("x") for _ in range(5)))
    assert reg._generations["x"] == 5  # noqa: SLF001


async def test_cancel_release_removes_entry() -> None:
    reg = CancellationRegistry.get()
    await reg.request_cancel("x")
    assert "x" in reg._generations  # noqa: SLF001
    reg.release("x")
    assert "x" not in reg._generations  # noqa: SLF001


async def test_cancel_release_idempotent() -> None:
    reg = CancellationRegistry.get()
    reg.release("nonexistent")  # no error
    reg.release("nonexistent")


async def test_cancel_post_release_snapshot_starts_zero() -> None:
    """After release, a fresh snapshot starts from 0 again."""
    reg = CancellationRegistry.get()
    await reg.request_cancel("x")
    assert reg._generations["x"] == 1  # noqa: SLF001
    reg.release("x")
    assert reg.snapshot("x") == 0
