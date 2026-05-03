"""Unit tests for council 3-stage tool (IT-003/F-01)."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from consult_mcp import server
from consult_mcp.agents.base import AgentOutput, CLIAgentError
from consult_mcp.tools.council import council


@pytest.fixture
def mock_registries(monkeypatch: pytest.MonkeyPatch) -> dict:
    fake_persona = MagicMock()
    fake_persona.name = "default"
    fake_persona.system_prompt = "x"

    fake_personas = MagicMock()
    fake_personas.get = MagicMock(return_value=fake_persona)
    fake_personas.names = MagicMock(return_value=["default"])

    instances: dict[str, MagicMock] = {}
    call_log: list[tuple[str, str]] = []

    def make_runner(name: str):
        async def run(prompt: str, system_prompt=None, timeout=None):
            call_log.append((name, prompt))
            return AgentOutput(
                content=f"answer-from-{name}", returncode=0, stdout="", stderr="",
                duration_seconds=0.01, sanitized_command=[name],
            )
        return run

    for name in ("claude", "codex", "gemini"):
        a = MagicMock()
        a.run = make_runner(name)
        instances[name] = a

    fake_agents = MagicMock()
    fake_agents.names = MagicMock(return_value=["claude", "codex", "gemini"])
    fake_agents.get = MagicMock(side_effect=lambda n: instances[n])

    monkeypatch.setattr(server, "_AGENTS", fake_agents)
    monkeypatch.setattr(server, "_PERSONAS", fake_personas)

    return {"instances": instances, "calls": call_log}


# ---- happy path ----

async def test_council_three_stages_run(mock_registries: dict) -> None:
    result = await council(
        agents=["claude", "codex", "gemini"],
        question="Should we use SQLite for our archive?",
    )
    assert result["status"] == "success"
    assert "stage1" in result and "stage2" in result and "stage3" in result
    assert len(result["stage1"]) == 3
    assert len(result["stage2"]) == 3
    assert result["stage3"]["status"] == "success"
    assert result["chairman"] == "claude"  # default = first agent
    # Each agent ran twice (Stage 1 + Stage 2) plus chairman ran once more (Stage 3).
    # Total: 2*3 + 1 = 7 calls.
    assert len(mock_registries["calls"]) == 7


async def test_stage2_uses_anonymized_labels(mock_registries: dict) -> None:
    """Stage 2 prompts must reference Response A/B/... not actual agent names."""
    await council(
        agents=["claude", "codex", "gemini"],
        question="x",
    )
    # Stage 2 prompts: indices 3, 4, 5 in call_log (after Stage 1 indices 0-2).
    stage2_prompts = [p for _agent, p in mock_registries["calls"][3:6]]
    for p in stage2_prompts:
        assert "Response A" in p
        assert "Response B" in p
        assert "Response C" in p
        # Anonymity: response text appears under anonymous label, not under agent name.
        assert "answer-from-claude" in p  # body text included, but unlabelled
        # Verify the section markers are anonymous (no "### claude" headers).
        assert "### claude" not in p
        assert "### codex" not in p
        assert "### gemini" not in p


async def test_stage3_synthesis_includes_all_responses(mock_registries: dict) -> None:
    await council(
        agents=["claude", "codex", "gemini"],
        question="Q?",
    )
    # Last call is Stage 3 (chairman synthesis).
    chairman_prompt = mock_registries["calls"][-1][1]
    for agent in ("claude", "codex", "gemini"):
        assert f"answer-from-{agent}" in chairman_prompt
    assert "Chairman" in chairman_prompt or "Stage 1" in chairman_prompt


async def test_explicit_chairman(mock_registries: dict) -> None:
    """chairman parameter overrides default."""
    result = await council(
        agents=["claude", "codex"],
        question="x",
        chairman="gemini",
    )
    assert result["chairman"] == "gemini"
    # Chairman call (last one) is to gemini.
    assert mock_registries["calls"][-1][0] == "gemini"


# ---- validation ----

async def test_too_few_agents(mock_registries: dict) -> None:
    result = await council(agents=["claude"], question="x")
    assert result["error"]["type"] == "invalid_agents_count"


async def test_too_many_agents(mock_registries: dict) -> None:
    result = await council(agents=["a"] * 7, question="x")
    assert result["error"]["type"] == "invalid_agents_count"


async def test_unknown_agent_in_list(mock_registries: dict) -> None:
    result = await council(agents=["claude", "ghost"], question="x")
    assert result["error"]["type"] == "unknown_agent"


async def test_unknown_chairman(mock_registries: dict) -> None:
    result = await council(
        agents=["claude", "codex"], question="x", chairman="ghost",
    )
    assert result["error"]["type"] == "unknown_chairman"


async def test_empty_question(mock_registries: dict) -> None:
    result = await council(agents=["claude", "codex"], question="  ")
    assert result["error"]["type"] == "empty_input"


async def test_server_not_initialized(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(server, "_AGENTS", None)
    monkeypatch.setattr(server, "_PERSONAS", None)
    result = await council(agents=["claude", "codex"], question="x")
    assert result["error"]["type"] == "server_not_initialized"


# ---- partial failure ----

async def test_all_stage1_failed_returns_error(
    mock_registries: dict,
) -> None:
    """If every Stage 1 agent crashes, council returns error before Stage 2."""
    for name in ("claude", "codex", "gemini"):
        async def fail(*a, **kw):
            raise CLIAgentError("dead", returncode=2)
        mock_registries["instances"][name].run = fail
    result = await council(
        agents=["claude", "codex", "gemini"], question="x",
    )
    # IT-008/C-01 unified taxonomy: all-stage1-failed is "failed" with partial=True.
    assert result["status"] == "failed"
    assert result["error"]["type"] == "all_stage1_failed"
    assert result["partial"] is True


async def test_partial_stage1_continues_to_stage2(
    mock_registries: dict,
) -> None:
    """One stage 1 failure → stage 2 still runs with remaining responses."""
    async def fail(*a, **kw):
        raise CLIAgentError("dead", returncode=2)
    mock_registries["instances"]["codex"].run = fail
    result = await council(
        agents=["claude", "codex", "gemini"], question="x",
    )
    # Stage 2 / 3 still ran since 2 of 3 Stage 1 succeeded.
    assert result["status"] in ("success", "partial")
    assert len(result["labels"]) == 2  # only 2 anonymized responses


# ---- ranking parse classification ----

async def test_stage2_parse_summary_classifies_responses(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """JSON response → 'json'; fuzzy → 'fuzzy'; gibberish → 'unparseable'."""
    fake_persona = MagicMock()
    fake_persona.name = "default"
    fake_persona.system_prompt = "x"
    fake_personas = MagicMock()
    fake_personas.get = MagicMock(return_value=fake_persona)
    fake_personas.names = MagicMock(return_value=["default"])

    # Stage 1 always succeeds; Stage 2 returns different shapes per agent.
    call_count = {"claude": 0, "codex": 0, "gemini": 0}
    stage2_response = {
        "claude": '["A", "B", "C"]',           # strict JSON
        "codex": "I prefer Response A then B",  # fuzzy
        "gemini": "uhhh",                       # unparseable
    }

    def make_runner(name: str):
        async def run(prompt: str, system_prompt=None, timeout=None):
            call_count[name] += 1
            if call_count[name] == 1:
                # Stage 1.
                return AgentOutput(
                    content=f"answer-{name}", returncode=0, stdout="", stderr="",
                    duration_seconds=0.01, sanitized_command=[],
                )
            # Stage 2 (and Stage 3 for chairman).
            return AgentOutput(
                content=stage2_response.get(name, "synth"),
                returncode=0, stdout="", stderr="",
                duration_seconds=0.01, sanitized_command=[],
            )
        return run

    instances: dict[str, MagicMock] = {}
    for name in ("claude", "codex", "gemini"):
        a = MagicMock()
        a.run = make_runner(name)
        instances[name] = a

    fake_agents = MagicMock()
    fake_agents.names = MagicMock(return_value=["claude", "codex", "gemini"])
    fake_agents.get = MagicMock(side_effect=lambda n: instances[n])

    monkeypatch.setattr(server, "_AGENTS", fake_agents)
    monkeypatch.setattr(server, "_PERSONAS", fake_personas)

    result = await council(
        agents=["claude", "codex", "gemini"], question="x",
    )
    summary = result["stage2_parse_summary"]
    assert summary["json"] == 1
    assert summary["fuzzy"] == 1
    assert summary["unparseable"] == 1


async def test_all_unparseable_still_synthesizes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """If all rankings are unparseable, Stage 3 still runs with a warning note."""
    fake_persona = MagicMock()
    fake_persona.name = "default"
    fake_persona.system_prompt = "x"
    fake_personas = MagicMock()
    fake_personas.get = MagicMock(return_value=fake_persona)
    fake_personas.names = MagicMock(return_value=["default"])

    # All responses are gibberish.
    instances: dict[str, MagicMock] = {}

    def make_runner(name: str):
        last_prompt: list[str] = []

        async def run(prompt: str, system_prompt=None, timeout=None):
            last_prompt.append(prompt)
            return AgentOutput(
                content="gibberish", returncode=0, stdout="", stderr="",
                duration_seconds=0.01, sanitized_command=[],
            )
        run._prompts = last_prompt  # type: ignore[attr-defined]
        return run

    for name in ("claude", "codex"):
        a = MagicMock()
        a.run = make_runner(name)
        instances[name] = a

    fake_agents = MagicMock()
    fake_agents.names = MagicMock(return_value=["claude", "codex"])
    fake_agents.get = MagicMock(side_effect=lambda n: instances[n])

    monkeypatch.setattr(server, "_AGENTS", fake_agents)
    monkeypatch.setattr(server, "_PERSONAS", fake_personas)

    result = await council(agents=["claude", "codex"], question="x")
    assert result["status"] == "success"
    assert result["stage2_parse_summary"]["unparseable"] == 2
    # Chairman's synthesis prompt should contain the warning note.
    chairman_prompts = instances["claude"].run._prompts  # type: ignore[attr-defined]
    synthesis_prompt = chairman_prompts[-1]
    assert "informal" in synthesis_prompt or "qualitative signals" in synthesis_prompt
