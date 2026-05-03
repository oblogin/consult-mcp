"""Validate the built-in persona files (C-02 + IT-002 additions)."""

from __future__ import annotations

import pytest

from consult_mcp.personas import PersonaRegistry

EXPECTED_NAMES = [
    "architect", "coder", "default", "planner",
    "researcher", "researcher_current", "reviewer", "skeptic",
]


@pytest.fixture
def fresh_registry(monkeypatch: pytest.MonkeyPatch) -> PersonaRegistry:
    """Drop the singleton so the test sees the real built-ins from disk."""
    monkeypatch.setattr(PersonaRegistry, "_instance", None)
    return PersonaRegistry.load(force=True)


def test_all_builtins_load(fresh_registry: PersonaRegistry) -> None:
    """All built-in personas are present after load()."""
    assert fresh_registry.names() == EXPECTED_NAMES


@pytest.mark.parametrize("name", EXPECTED_NAMES)
def test_each_persona_has_description(name: str, fresh_registry: PersonaRegistry) -> None:
    p = fresh_registry.get(name)
    # 3-15 words is a soft target; we check non-empty + reasonable bounds.
    word_count = len(p.description.split())
    assert 3 <= word_count <= 20, f"{name} description has {word_count} words"


@pytest.mark.parametrize("name", EXPECTED_NAMES)
def test_each_system_prompt_under_token_budget(
    name: str, fresh_registry: PersonaRegistry,
) -> None:
    """system_prompt stays under 500 chars (token economy guideline)."""
    p = fresh_registry.get(name)
    assert len(p.system_prompt) <= 500, (
        f"{name} system_prompt is {len(p.system_prompt)} chars (limit 500)"
    )


@pytest.mark.parametrize("name", EXPECTED_NAMES)
def test_no_redundant_ai_self_introduction(
    name: str, fresh_registry: PersonaRegistry,
) -> None:
    """No 'You are an AI' boilerplate — the agent already knows it's an AI."""
    prompt = fresh_registry.get(name).system_prompt.lower()
    assert "you are an ai" not in prompt, f"{name} has redundant AI-self-introduction"


def test_descriptions_method_returns_all(fresh_registry: PersonaRegistry) -> None:
    descs = fresh_registry.descriptions()
    assert sorted(descs.keys()) == EXPECTED_NAMES
    for name in EXPECTED_NAMES:
        assert descs[name]  # non-empty


def test_reviewer_persona_mentions_json(fresh_registry: PersonaRegistry) -> None:
    """The reviewer persona must request JSON output (so findings parser works)."""
    prompt = fresh_registry.get("reviewer").system_prompt.lower()
    assert "json" in prompt
    assert "findings" in prompt
    assert "severity" in prompt


def test_skeptic_persona_pushes_back(fresh_registry: PersonaRegistry) -> None:
    """The skeptic persona must instruct the agent to push back (anti-sycophancy)."""
    prompt = fresh_registry.get("skeptic").system_prompt.lower()
    # Anti-sycophancy signal words.
    assert any(w in prompt for w in ("push back", "weakness", "counter-", "skeptic")), prompt
    assert any(w in prompt for w in ("don't reflex", "not reflex", "do not reflex")), prompt


def test_planner_persona_requests_json_output(fresh_registry: PersonaRegistry) -> None:
    """The planner persona must request JSON output (so planner tool can parse)."""
    prompt = fresh_registry.get("planner").system_prompt.lower()
    assert "json" in prompt
    assert "tasks" in prompt
    assert "depends_on" in prompt
