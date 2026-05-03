"""Unit tests for ``planner`` MCP tool (IT-004/A-02)."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from consult_mcp import server
from consult_mcp.agents.base import AgentOutput
from consult_mcp.tools.planner import _parse_plan, planner


@pytest.fixture
def mock_registries(monkeypatch: pytest.MonkeyPatch) -> dict:
    fake_persona = MagicMock()
    fake_persona.name = "planner"
    fake_persona.system_prompt = "Plan it."

    fake_personas = MagicMock()
    fake_personas.get = MagicMock(return_value=fake_persona)
    fake_personas.names = MagicMock(return_value=["default", "planner"])

    fake_agent = MagicMock()
    # Default response is a valid plan.
    fake_agent.run = AsyncMock(return_value=AgentOutput(
        content='{"summary":"plan","tasks":[{"id":"T1","title":"setup","depends_on":[],"estimated_size":"S"}]}',
        returncode=0, stdout="", stderr="",
        duration_seconds=0.05, sanitized_command=["claude"],
    ))
    fake_agents = MagicMock()
    fake_agents.get = MagicMock(return_value=fake_agent)
    fake_agents.names = MagicMock(return_value=["claude", "codex", "gemini"])

    monkeypatch.setattr(server, "_AGENTS", fake_agents)
    monkeypatch.setattr(server, "_PERSONAS", fake_personas)

    return {"agent": fake_agent, "personas": fake_personas}


# ---- happy paths ----

async def test_planner_happy_tree(mock_registries: dict) -> None:
    result = await planner(agent="claude", problem="Build a CLI todo app")
    assert result["status"] == "success"
    assert result["depth"] == "tree"
    assert result["plan"]["tasks"][0]["id"] == "T1"


async def test_planner_flat_strips_dependencies(mock_registries: dict) -> None:
    """depth=flat → all tasks have depends_on=[] regardless of agent output."""
    mock_registries["agent"].run = AsyncMock(return_value=AgentOutput(
        content='{"summary":"x","tasks":[{"id":"T1","title":"a","depends_on":[],"estimated_size":"S"},{"id":"T2","title":"b","depends_on":["T1"],"estimated_size":"M"}]}',
        returncode=0, stdout="", stderr="", duration_seconds=0.0, sanitized_command=[],
    ))
    result = await planner(agent="claude", problem="x", depth="flat")
    assert result["status"] == "success"
    for t in result["plan"]["tasks"]:
        assert t["depends_on"] == []


async def test_planner_inserts_depth_prefix_in_prompt(mock_registries: dict) -> None:
    await planner(agent="claude", problem="X", depth="tree")
    prompt = mock_registries["agent"].run.await_args.kwargs["prompt"]
    assert "depends_on" in prompt
    assert "## Problem\nX" in prompt


async def test_planner_uses_planner_persona(mock_registries: dict) -> None:
    await planner(agent="claude", problem="x")
    kwargs = mock_registries["agent"].run.await_args.kwargs
    assert kwargs["system_prompt"] == "Plan it."


# ---- parse fallback ----

async def test_planner_parse_failure_returns_raw(mock_registries: dict) -> None:
    """Non-JSON response → status=success but parse_error=True with raw text."""
    mock_registries["agent"].run = AsyncMock(return_value=AgentOutput(
        content="I think you should just write some code first.",
        returncode=0, stdout="", stderr="", duration_seconds=0.0, sanitized_command=[],
    ))
    result = await planner(agent="claude", problem="x")
    assert result["status"] == "success"
    assert result["parse_error"] is True
    assert "raw_response" in result


async def test_planner_returns_raw_when_no_tasks(mock_registries: dict) -> None:
    """Valid JSON but tasks list empty → also parse_error."""
    mock_registries["agent"].run = AsyncMock(return_value=AgentOutput(
        content='{"summary":"empty plan","tasks":[]}',
        returncode=0, stdout="", stderr="", duration_seconds=0.0, sanitized_command=[],
    ))
    result = await planner(agent="claude", problem="x")
    assert result.get("parse_error") is True


# ---- _parse_plan unit ----

def test_parse_plan_inline_json() -> None:
    text = '{"summary":"s","tasks":[{"id":"T1","title":"t","depends_on":[],"estimated_size":"M"}]}'
    parsed = _parse_plan(text, depth="tree")
    assert parsed is not None
    assert parsed["tasks"][0]["estimated_size"] == "M"


def test_parse_plan_fenced_json() -> None:
    text = "Here you go:\n```json\n{\"summary\":\"s\",\"tasks\":[{\"id\":\"T1\",\"title\":\"t\"}]}\n```"
    parsed = _parse_plan(text, depth="tree")
    assert parsed is not None
    assert parsed["tasks"][0]["estimated_size"] == "M"  # default fallback


def test_parse_plan_unknown_size_defaults_to_M() -> None:
    text = '{"summary":"s","tasks":[{"id":"T1","title":"t","estimated_size":"XL"}]}'
    parsed = _parse_plan(text, depth="tree")
    assert parsed["tasks"][0]["estimated_size"] == "M"


def test_parse_plan_skips_malformed_entries() -> None:
    text = (
        '{"summary":"s","tasks":['
        '{"id":"T1","title":"good"},'
        '{"id":"","title":"missing-id"},'
        '{"id":"T3"},'                     # missing title
        '{"id":"T4","title":"good2"}'
        ']}'
    )
    parsed = _parse_plan(text, depth="tree")
    ids = [t["id"] for t in parsed["tasks"]]
    assert ids == ["T1", "T4"]


def test_parse_plan_returns_none_for_invalid_json() -> None:
    assert _parse_plan("not json at all", depth="tree") is None


def test_parse_plan_returns_none_when_missing_tasks() -> None:
    assert _parse_plan('{"summary":"x"}', depth="tree") is None


def test_parse_plan_flat_strips_depends_on() -> None:
    text = '{"summary":"s","tasks":[{"id":"T1","title":"t","depends_on":["T0"]}]}'
    parsed = _parse_plan(text, depth="flat")
    assert parsed["tasks"][0]["depends_on"] == []


def test_parse_plan_filters_non_string_deps() -> None:
    text = '{"summary":"s","tasks":[{"id":"T1","title":"t","depends_on":["T0",42,null]}]}'
    parsed = _parse_plan(text, depth="tree")
    assert parsed["tasks"][0]["depends_on"] == ["T0"]


# ---- validation ----

async def test_planner_unknown_agent(mock_registries: dict) -> None:
    result = await planner(agent="ghost", problem="x")
    assert result["error"]["type"] == "unknown_agent"


async def test_planner_invalid_depth(mock_registries: dict) -> None:
    result = await planner(agent="claude", problem="x", depth="recursive")
    assert result["error"]["type"] == "invalid_depth"


async def test_planner_empty_problem(mock_registries: dict) -> None:
    result = await planner(agent="claude", problem="  ")
    assert result["error"]["type"] == "empty_input"


async def test_planner_server_not_initialized(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(server, "_AGENTS", None)
    monkeypatch.setattr(server, "_PERSONAS", None)
    result = await planner(agent="claude", problem="x")
    assert result["error"]["type"] == "server_not_initialized"
