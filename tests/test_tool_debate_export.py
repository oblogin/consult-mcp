"""Tests for ``debate_export`` MCP tool (IT-006/A-01).

Covers the matrix from the iteration plan:
- happy markdown / json roundtrip
- failed turn callout (incl. newline-in-error-message escape)
- running / cancelled / error states
- not_found / invalid_format / invalid_truncate
- YAML injection via topic
- markdown injection via body
- empty transcript
- legacy archive shape (missing duration)
- truncate_body_chars
- payload_too_large
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest
import yaml

from consult_mcp.debate.archive import Archive, archive_save
from consult_mcp.debate.state import (
    CancellationRegistry,
    DebateState,
    DebateStore,
    DebateTurn,
)
from consult_mcp.tools.debate_export import (
    MAX_OUTPUT_BYTES,
    TRUNCATION_SUFFIX,
    debate_export,
)


@pytest.fixture(autouse=True)
def fresh_singletons(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(DebateStore, "_instance", None)
    monkeypatch.setattr(CancellationRegistry, "_instance", None)
    monkeypatch.setattr(Archive, "_instance", None)
    Archive.get(tmp_path / "archive.db")


def _make_state(
    *,
    debate_id: str = "deb-001",
    state: str = "completed",
    topic: str = "Cats vs dogs",
    agents: tuple[str, ...] = ("claude", "codex"),
    turns: list[DebateTurn] | None = None,
    finished_at: datetime | None = datetime(2026, 5, 3, 12, 0, tzinfo=timezone.utc),
    terminated_by: str | None = "max_turns",
    error_message: str | None = None,
) -> DebateState:
    return DebateState(
        id=debate_id,
        agents=list(agents),
        topic=topic,
        persona="default",
        max_turns=4,
        history_window=4,
        terminator_spec="max_turns",
        timeout_seconds_per_turn=60.0,
        started_at=datetime(2026, 5, 3, 11, 0, tzinfo=timezone.utc),
        state=state,
        finished_at=finished_at,
        terminated_by=terminated_by,
        error_message=error_message,
        transcript=turns or [],
    )


def _good_turn(idx: int, agent: str = "claude", body: str = "hello") -> DebateTurn:
    return DebateTurn(
        index=idx,
        role=agent,
        speaker_idx=0,
        response=body,
        duration_seconds=1.5,
        succeeded=True,
        error=None,
    )


def _failed_turn(idx: int, agent: str = "codex", err: str = "timeout") -> DebateTurn:
    return DebateTurn(
        index=idx,
        role=agent,
        speaker_idx=1,
        response="",
        duration_seconds=0.0,
        succeeded=False,
        error=err,
    )


# ---------------------------------------------------------------------------
# 1. happy markdown
# ---------------------------------------------------------------------------


async def test_markdown_happy_path() -> None:
    state = _make_state(turns=[_good_turn(0), _good_turn(1, "codex", body="hi back")])
    await DebateStore.get().add(state)

    result = await debate_export(debate_id="deb-001", format="md")
    assert result["status"] == "success"
    assert result["format"] == "md"
    md = result["content"]
    assert md.startswith("---\n")
    fm_end = md.find("---\n", 4)
    assert fm_end > 0
    fm = yaml.safe_load(md[4:fm_end])
    assert fm["debate_id"] == "deb-001"
    assert fm["state"] == "completed"
    assert fm["agents"] == ["claude", "codex"]
    assert fm["schema_version"] == 1
    assert fm["turn_count"] == 2
    assert "## Turn 1 — claude (took 1.50s)" in md
    assert "## Turn 2 — codex (took 1.50s)" in md


# ---------------------------------------------------------------------------
# 2. JSON roundtrip — output deserialises back to a payload matching schema
# ---------------------------------------------------------------------------


async def test_json_roundtrip_schema_v1() -> None:
    state = _make_state(turns=[_good_turn(0)])
    await DebateStore.get().add(state)

    result = await debate_export(debate_id="deb-001", format="json")
    assert result["status"] == "success"
    assert result["format"] == "json"
    payload = result["content"]
    assert payload["schema_version"] == 1
    assert payload["debate_id"] == "deb-001"
    assert payload["state"] == "completed"
    assert payload["source"] == "memory"
    assert len(payload["turns"]) == 1
    assert payload["turns"][0]["status"] == "success"
    assert payload["turns"][0]["body"] == "hello"


# ---------------------------------------------------------------------------
# 3. Failed turn — callout, newline-in-error escaped
# ---------------------------------------------------------------------------


async def test_failed_turn_callout_with_newlines() -> None:
    state = _make_state(turns=[_failed_turn(0, err="line one\nline two")])
    await DebateStore.get().add(state)

    result = await debate_export(debate_id="deb-001", format="md")
    md = result["content"]
    assert "## Turn 1 — codex (FAILED)" in md
    # Newline must be escaped so the callout block stays a single line.
    assert "> **FAILED:** line one\\nline two" in md


# ---------------------------------------------------------------------------
# 4. Running snapshot — frontmatter has nullable finished_at + warning callout
# ---------------------------------------------------------------------------


async def test_running_snapshot_marker() -> None:
    state = _make_state(
        state="running",
        finished_at=None,
        terminated_by=None,
        turns=[_good_turn(0)],
    )
    await DebateStore.get().add(state)

    result = await debate_export(debate_id="deb-001", format="md")
    md = result["content"]
    fm = yaml.safe_load(md.split("---\n")[1])
    assert fm["state"] == "running"
    assert fm["finished_at"] is None
    assert fm["terminated_by"] is None
    assert "still running" in md


# ---------------------------------------------------------------------------
# 5. Cancelled state — exported, terminated_by populated
# ---------------------------------------------------------------------------


async def test_cancelled_state_export() -> None:
    state = _make_state(state="cancelled", terminated_by="cancel")
    await DebateStore.get().add(state)

    result = await debate_export(debate_id="deb-001", format="json")
    payload = result["content"]
    assert payload["state"] == "cancelled"
    assert payload["terminated_by"] == "cancel"


# ---------------------------------------------------------------------------
# 6. Unknown id → not_found
# ---------------------------------------------------------------------------


async def test_unknown_debate_id_returns_not_found() -> None:
    result = await debate_export(debate_id="ghost", format="md")
    assert result["status"] == "error"
    assert result["error"]["type"] == "not_found"


# ---------------------------------------------------------------------------
# 7. Invalid format
# ---------------------------------------------------------------------------


async def test_invalid_format() -> None:
    result = await debate_export(debate_id="any", format="xml")
    assert result["status"] == "error"
    assert result["error"]["type"] == "invalid_format"


# ---------------------------------------------------------------------------
# 8. YAML injection through topic — frontmatter still parses
# ---------------------------------------------------------------------------


async def test_yaml_injection_in_topic_does_not_break_frontmatter() -> None:
    nasty = "evil: stuff\n---\nkey: pwned"
    state = _make_state(topic=nasty, turns=[_good_turn(0)])
    await DebateStore.get().add(state)

    result = await debate_export(debate_id="deb-001", format="md")
    md = result["content"]
    fm_block = md.split("---\n")[1]
    fm = yaml.safe_load(fm_block)
    # Topic is rendered as the H1 heading, not a frontmatter field — but the
    # frontmatter must still be a clean dict with the normal keys.
    assert fm["debate_id"] == "deb-001"
    assert "evil" not in fm  # nasty content didn't sneak into metadata
    assert fm["turn_count"] == 1


# ---------------------------------------------------------------------------
# 9. Markdown injection through body — fake heading doesn't break document
# ---------------------------------------------------------------------------


async def test_markdown_injection_in_body_does_not_corrupt_structure() -> None:
    nasty_body = "## Turn 99 — fake\n```\nunclosed fence"
    state = _make_state(turns=[_good_turn(0, body=nasty_body)])
    await DebateStore.get().add(state)

    result = await debate_export(debate_id="deb-001", format="md")
    md = result["content"]
    # Real turn header is present once at its expected position; the fake one
    # in the body still appears verbatim (we don't escape body — that would lose
    # fidelity), but the document boundary structure is intact:
    assert md.count("## Turn 1 — claude") == 1  # only real header
    # Frontmatter block parses cleanly regardless of body content.
    fm = yaml.safe_load(md.split("---\n")[1])
    assert fm["turn_count"] == 1


# ---------------------------------------------------------------------------
# 10. Empty transcript — valid markdown
# ---------------------------------------------------------------------------


async def test_empty_transcript_renders() -> None:
    state = _make_state(turns=[])
    await DebateStore.get().add(state)

    result = await debate_export(debate_id="deb-001", format="md")
    assert result["status"] == "success"
    md = result["content"]
    assert "_No turns recorded._" in md


# ---------------------------------------------------------------------------
# 11. Legacy archive shape — missing duration tolerated
# ---------------------------------------------------------------------------


async def test_legacy_archive_missing_duration() -> None:
    # Save a debate with a turn that has duration_seconds=0.0 (proxy for "missing").
    # The from_archive_dict path goes through DebateTurn.from_dict which defaults
    # duration_seconds to 0.0 if absent — so we exercise an effectively-missing
    # field through the archive round-trip.
    legacy_turn = DebateTurn(
        index=0, role="claude", speaker_idx=0, response="ok",
        duration_seconds=0.0, succeeded=True, error=None,
    )
    state = _make_state(debate_id="deb-arch", turns=[legacy_turn])
    await archive_save(state)
    # Don't add to memory — must come from archive.
    assert await DebateStore.get().get_by_id("deb-arch") is None

    result = await debate_export(debate_id="deb-arch", format="json")
    payload = result["content"]
    assert payload["source"] == "archive"
    assert payload["turns"][0]["status"] == "success"
    # 0.0 duration roundtrips through DebateTurn.from_dict; no exception.
    assert payload["turns"][0]["duration_seconds"] == 0.0


# ---------------------------------------------------------------------------
# 12. truncate_body_chars shortens bodies + preserves suffix
# ---------------------------------------------------------------------------


async def test_truncate_body_chars_caps_long_bodies() -> None:
    long_body = "x" * 5000
    state = _make_state(turns=[_good_turn(0, body=long_body)])
    await DebateStore.get().add(state)

    result = await debate_export(debate_id="deb-001", format="json", truncate_body_chars=100)
    payload = result["content"]
    body = payload["turns"][0]["body"]
    assert body.startswith("x" * 100)
    assert body.endswith(TRUNCATION_SUFFIX)
    assert len(body) == 100 + len(TRUNCATION_SUFFIX)


# ---------------------------------------------------------------------------
# 13. payload_too_large — refuses to ship 6 MiB markdown without truncation
# ---------------------------------------------------------------------------


async def test_payload_too_large_returns_error() -> None:
    huge = "y" * (MAX_OUTPUT_BYTES + 1024)  # one big turn over the limit
    state = _make_state(turns=[_good_turn(0, body=huge)])
    await DebateStore.get().add(state)

    result = await debate_export(debate_id="deb-001", format="md")
    assert result["status"] == "error"
    assert result["error"]["type"] == "payload_too_large"
    assert result["error"]["approx_bytes"] > MAX_OUTPUT_BYTES


# ---------------------------------------------------------------------------
# 14. truncate_body_chars=N rescues a payload_too_large case
# ---------------------------------------------------------------------------


async def test_truncate_rescues_payload_too_large() -> None:
    huge = "y" * (MAX_OUTPUT_BYTES + 1024)
    state = _make_state(turns=[_good_turn(0, body=huge)])
    await DebateStore.get().add(state)

    result = await debate_export(
        debate_id="deb-001", format="md", truncate_body_chars=500,
    )
    assert result["status"] == "success"


# ---------------------------------------------------------------------------
# 15. negative truncate_body_chars rejected
# ---------------------------------------------------------------------------


async def test_negative_truncate_chars_rejected() -> None:
    result = await debate_export(debate_id="x", format="md", truncate_body_chars=-1)
    assert result["status"] == "error"
    assert result["error"]["type"] == "invalid_truncate"
