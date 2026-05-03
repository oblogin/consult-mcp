"""Tests for ``delegate_implementation`` MCP tool (IT-010/A-02 + B-01).

Mocks all four sub-tools (``_planner_impl``, ``_implement_impl``,
``_diff_review_impl``, ``_codereview_impl``) so we exercise orchestration
without touching real CLIs.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from consult_mcp import server
from consult_mcp.tools import delegate_implementation as delegate_mod
from consult_mcp.tools.delegate_implementation import delegate_implementation


@pytest.fixture(autouse=True)
def fake_registries(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_personas = MagicMock()
    fake_personas.names = MagicMock(return_value=["default"])
    fake_agents = MagicMock()
    fake_agents.names = MagicMock(return_value=["claude", "codex", "gemini"])
    monkeypatch.setattr(server, "_AGENTS", fake_agents)
    monkeypatch.setattr(server, "_PERSONAS", fake_personas)


@pytest.fixture
def mock_subtools(monkeypatch: pytest.MonkeyPatch) -> dict:
    """Mock all 4 sub-tools and return their mocks for per-test customization."""
    planner = AsyncMock()
    impl = AsyncMock()
    diff_rev = AsyncMock()
    code_rev = AsyncMock()

    # Sensible defaults — happy path everywhere.
    planner.return_value = {
        "status": "success",
        "agent": "claude",
        "plan": {
            "summary": "test",
            "tasks": [{"id": "T1", "title": "do stuff", "depends_on": [], "estimated_size": "S"}],
        },
        "depth": "tree",
        "metadata": {},
    }
    impl.return_value = {
        "status": "success",
        "agent": "codex",
        "response": "implemented",
        "mode": "git",
        "diff": {"text": "diff --git ...", "stat": "1 file", "truncated": False},
        "files_modified": ["foo.py"],
        "files_created": [],
        "files_deleted": [],
        "metadata": {"duration_seconds": 1.0, "returncode": 0},
    }
    diff_rev.return_value = {
        "status": "success",
        "reviews": [{"status": "success", "agent": "claude", "response": "ok"}],
        "summary_metrics": {"total": 1, "succeeded": 1, "failed": 0,
                             "wall_time_seconds": 0.1, "max_duration_seconds": 0.1},
    }
    code_rev.return_value = {
        "status": "success",
        "reviews": [{"status": "success", "agent": "claude", "response": "ok",
                     "findings": {"summary": "", "findings": []}}],
        "summary": {"total": 1, "succeeded": 1, "failed": 0,
                    "wall_time_seconds": 0.1, "max_duration_seconds": 0.1},
    }

    monkeypatch.setattr(delegate_mod, "_planner_impl", planner)
    monkeypatch.setattr(delegate_mod, "_implement_impl", impl)
    monkeypatch.setattr(delegate_mod, "_diff_review_impl", diff_rev)
    monkeypatch.setattr(delegate_mod, "_codereview_impl", code_rev)
    return {"planner": planner, "implement": impl, "diff_review": diff_rev,
            "codereview": code_rev}


# ---------------------------------------------------------------------------
# 1. happy path — all three stages ok
# ---------------------------------------------------------------------------


async def test_happy_path_all_three_stages_ok(mock_subtools: dict) -> None:
    result = await delegate_implementation(task="Build /healthz", base_path="/repo")
    assert result["status"] == "success"
    assert result["stage_failed"] is None
    assert result["plan"]["status"] == "success"
    assert result["implementation"]["status"] == "success"
    assert result["reviews"]["status"] == "success"
    durations = result["metadata"]["duration_seconds_per_stage"]
    assert set(durations) == {"plan", "implement", "review"}


# ---------------------------------------------------------------------------
# 2. plan error → stop, implement & review NOT called
# ---------------------------------------------------------------------------


async def test_plan_error_stops_pipeline(mock_subtools: dict) -> None:
    mock_subtools["planner"].return_value = {
        "status": "error", "error": {"type": "cli_error", "message": "boom"},
    }

    result = await delegate_implementation(task="x", base_path="/r")
    assert result["status"] == "error"
    assert result["stage_failed"] == "plan"
    assert result["implementation"] is None
    assert result["reviews"] is None
    mock_subtools["implement"].assert_not_called()
    mock_subtools["diff_review"].assert_not_called()
    mock_subtools["codereview"].assert_not_called()


# ---------------------------------------------------------------------------
# 3. parse_error with non-empty raw_response → uses raw as plan_text
# ---------------------------------------------------------------------------


async def test_parse_error_with_raw_proceeds(mock_subtools: dict) -> None:
    mock_subtools["planner"].return_value = {
        "status": "success", "agent": "claude",
        "raw_response": "Step 1: do thing\nStep 2: do other thing",
        "parse_error": True, "metadata": {},
    }

    await delegate_implementation(task="x", base_path="/r")

    # Implement should have been invoked with the raw text as plan.
    mock_subtools["implement"].assert_called_once()
    call_kwargs = mock_subtools["implement"].call_args.kwargs
    assert "Step 1" in call_kwargs["plan"]


# ---------------------------------------------------------------------------
# 4. parse_error with empty raw_response → fail fast
# ---------------------------------------------------------------------------


async def test_parse_error_with_empty_raw_fails(mock_subtools: dict) -> None:
    mock_subtools["planner"].return_value = {
        "status": "success", "agent": "claude",
        "raw_response": "   ", "parse_error": True, "metadata": {},
    }

    result = await delegate_implementation(task="x", base_path="/r")
    assert result["status"] == "error"
    assert result["stage_failed"] == "plan"
    assert result.get("reason") == "parser_failed_no_raw_output"
    mock_subtools["implement"].assert_not_called()


# ---------------------------------------------------------------------------
# 5. implement error WITH partial_diff → review run from partial diff
# ---------------------------------------------------------------------------


async def test_implement_error_with_partial_diff_runs_review(mock_subtools: dict) -> None:
    mock_subtools["implement"].return_value = {
        "status": "error",
        "error": {"type": "cli_error", "message": "boom"},
        "partial_diff": {"mode": "git", "diff_text": "partial",
                         "files_modified": ["a.py"], "files_created": []},
        "metadata": {"duration_seconds": 1.0, "mode": "git"},
    }

    result = await delegate_implementation(task="x", base_path="/r")
    assert result["status"] == "partial_error"
    assert result["stage_failed"] == "implement"
    mock_subtools["diff_review"].assert_called_once()
    assert result["reviews"]["mode"] == "diff_review"


# ---------------------------------------------------------------------------
# 6. implement error WITHOUT diff but with files → codereview fallback
# ---------------------------------------------------------------------------


async def test_implement_error_without_diff_falls_back_to_codereview(mock_subtools: dict) -> None:
    mock_subtools["implement"].return_value = {
        "status": "error",
        "error": {"type": "cli_error", "message": "boom"},
        "partial_diff": {"mode": "mtime", "files_modified": ["only.py"]},
        "metadata": {"duration_seconds": 1.0, "mode": "mtime"},
    }

    result = await delegate_implementation(task="x", base_path="/r")
    assert result["status"] == "partial_error"
    mock_subtools["codereview"].assert_called_once()
    mock_subtools["diff_review"].assert_not_called()
    assert result["reviews"]["mode"] == "codereview"


# ---------------------------------------------------------------------------
# 7. implement error with no diff and no files → review skipped
# ---------------------------------------------------------------------------


async def test_implement_error_no_changes_skips_review(mock_subtools: dict) -> None:
    mock_subtools["implement"].return_value = {
        "status": "error",
        "error": {"type": "cli_error", "message": "boom"},
        "partial_diff": {"mode": "git"},  # no diff_text, no files
        "metadata": {"duration_seconds": 1.0, "mode": "git"},
    }

    result = await delegate_implementation(task="x", base_path="/r")
    assert result["status"] == "partial_error"
    assert result["reviews"]["status"] == "skipped"
    assert result["reviews"]["reason"] == "no_changes_detected"
    mock_subtools["diff_review"].assert_not_called()
    mock_subtools["codereview"].assert_not_called()


# ---------------------------------------------------------------------------
# 8. mtime-mode success without diff_text → codereview fallback
# ---------------------------------------------------------------------------


async def test_success_mtime_mode_uses_codereview(mock_subtools: dict) -> None:
    mock_subtools["implement"].return_value = {
        "status": "success", "agent": "codex",
        "response": "wrote files", "mode": "mtime",
        "files_modified": ["a.py"], "files_created": ["b.py"], "files_deleted": [],
        "metadata": {"duration_seconds": 1.0, "returncode": 0},
    }

    result = await delegate_implementation(task="x", base_path="/r")
    assert result["status"] == "success"
    mock_subtools["codereview"].assert_called_once()
    mock_subtools["diff_review"].assert_not_called()


# ---------------------------------------------------------------------------
# 9. invalid planner_agent → unknown_agent
# ---------------------------------------------------------------------------


async def test_invalid_planner_agent(mock_subtools: dict) -> None:
    result = await delegate_implementation(
        task="x", base_path="/r", planner_agent="ghost",
    )
    assert result["status"] == "error"
    assert result["error"]["type"] == "unknown_agent"
    mock_subtools["planner"].assert_not_called()


# ---------------------------------------------------------------------------
# 10. invalid reviewer in list → unknown_agent
# ---------------------------------------------------------------------------


async def test_invalid_reviewer_agent(mock_subtools: dict) -> None:
    result = await delegate_implementation(
        task="x", base_path="/r", reviewer_agents=["claude", "ghost"],
    )
    assert result["status"] == "error"
    assert result["error"]["type"] == "unknown_agent"


# ---------------------------------------------------------------------------
# 11. default reviewer pool excludes implementer
# ---------------------------------------------------------------------------


async def test_default_reviewers_exclude_implementer(mock_subtools: dict) -> None:
    result = await delegate_implementation(
        task="x", base_path="/r", implementer_agent="claude",
    )
    chosen = result["metadata"]["reviewers"]
    assert "claude" not in chosen
    assert len(chosen) == 2  # gemini + codex


# ---------------------------------------------------------------------------
# 12. explicit empty reviewer_agents → review skipped
# ---------------------------------------------------------------------------


async def test_empty_reviewers_explicit(mock_subtools: dict) -> None:
    result = await delegate_implementation(
        task="x", base_path="/r", reviewer_agents=[],
    )
    assert result["reviews"]["status"] == "skipped"
    assert result["reviews"]["reason"] == "explicit_empty_reviewers"
    mock_subtools["diff_review"].assert_not_called()
    mock_subtools["codereview"].assert_not_called()


# ---------------------------------------------------------------------------
# 13. partial reviewer failures → status partial_success
# ---------------------------------------------------------------------------


async def test_partial_reviewer_failure_yields_partial_success(mock_subtools: dict) -> None:
    mock_subtools["diff_review"].return_value = {
        "status": "partial",  # one reviewer succeeded, one failed
        "reviews": [
            {"status": "success", "agent": "claude"},
            {"status": "error", "agent": "gemini", "error": {"type": "cli_error"}},
        ],
        "summary_metrics": {"total": 2, "succeeded": 1, "failed": 1,
                             "wall_time_seconds": 0.1, "max_duration_seconds": 0.1},
    }

    result = await delegate_implementation(task="x", base_path="/r")
    assert result["status"] == "partial_success"
    assert result["stage_failed"] is None
    assert result["reviews"]["status"] == "partial"


# ---------------------------------------------------------------------------
# 14. validation: empty task / base_path
# ---------------------------------------------------------------------------


async def test_empty_task_rejected(mock_subtools: dict) -> None:
    result = await delegate_implementation(task="  ", base_path="/r")
    assert result["status"] == "error"
    assert result["error"]["type"] == "empty_input"


async def test_empty_base_path_rejected(mock_subtools: dict) -> None:
    result = await delegate_implementation(task="x", base_path="")
    assert result["status"] == "error"
    assert result["error"]["type"] == "empty_input"
