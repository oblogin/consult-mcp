"""Unit tests for AgentRegistry (B-04)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from consult_mcp.agents import AgentRegistry, BaseCLIAgent, ClaudeAgent
from consult_mcp.agents.registry import _resolve_class, _validate

# ---- Built-in load (no monkeypatching — uses real built-in configs) ----

def test_load_returns_three_builtin_agents() -> None:
    """Fresh load picks up all 3 built-in configs."""
    reg = AgentRegistry.load(force=True)
    assert reg.names() == ["claude", "codex", "gemini"]


def test_get_returns_correct_subclass_instances() -> None:
    """get(name) returns instance of the right subclass."""
    reg = AgentRegistry.load(force=True)
    assert type(reg.get("claude")).__name__ == "ClaudeAgent"
    assert type(reg.get("codex")).__name__ == "CodexAgent"
    assert type(reg.get("gemini")).__name__ == "GeminiAgent"


def test_get_raises_keyerror_with_helpful_message() -> None:
    """Unknown name raises KeyError listing available agents."""
    reg = AgentRegistry.load(force=True)
    with pytest.raises(KeyError) as exc_info:
        reg.get("nonexistent")
    msg = str(exc_info.value)
    assert "nonexistent" in msg
    assert "claude" in msg  # available agents listed in message


def test_load_singleton_caches_unless_forced() -> None:
    """Without force=True, repeated load() returns the same instance."""
    a = AgentRegistry.load(force=True)
    b = AgentRegistry.load()
    assert a is b
    c = AgentRegistry.load(force=True)
    assert c is not a  # force=True rebuilds


def test_reload_replaces_in_place() -> None:
    """reload() updates _agents without changing the singleton identity."""
    reg = AgentRegistry.load(force=True)
    before_id = id(reg)
    reg.reload()
    assert id(reg) == before_id
    assert "claude" in reg.names()


# ---- User override (uses tmp_path + monkeypatch) ----

def _write_user_config(user_dir: Path, name: str, **overrides) -> None:
    """Write a user override JSON for given agent name."""
    user_dir.mkdir(parents=True, exist_ok=True)
    cfg = {
        "name": name,
        "command": ["fake-binary"],
        "internal_args": ["--custom"],
        "timeout_seconds": 60,
        "agent_class": "consult_mcp.agents.claude.ClaudeAgent",
    }
    cfg.update(overrides)
    (user_dir / f"{name}.json").write_text(json.dumps(cfg), encoding="utf-8")


@pytest.fixture
def fake_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Redirect ~/.consult-mcp/agents/ to a tmp dir."""
    fake = tmp_path / "home"
    fake.mkdir()
    monkeypatch.setattr(Path, "home", lambda: fake)
    return fake


def test_user_override_replaces_builtin(fake_home: Path) -> None:
    """User config with same 'name' as built-in wins."""
    _write_user_config(
        fake_home / ".consult-mcp" / "agents",
        "claude",
        command=["custom-claude"],
        internal_args=["--my-flag"],
    )
    reg = AgentRegistry.load(force=True)
    overridden = reg.get("claude")
    assert overridden.command == ["custom-claude"]
    assert overridden.internal_args == ["--my-flag"]


def test_user_added_agent_appears_in_registry(fake_home: Path) -> None:
    """Brand-new agent name from user dir is added (not just override)."""
    _write_user_config(fake_home / ".consult-mcp" / "agents", "myagent")
    reg = AgentRegistry.load(force=True)
    assert "myagent" in reg.names()
    assert isinstance(reg.get("myagent"), ClaudeAgent)


def test_malformed_user_json_is_skipped(fake_home: Path) -> None:
    """Broken JSON file is skipped, others still load."""
    user_dir = fake_home / ".consult-mcp" / "agents"
    user_dir.mkdir(parents=True)
    (user_dir / "broken.json").write_text("{not valid json", encoding="utf-8")
    _write_user_config(user_dir, "valid_extra")
    reg = AgentRegistry.load(force=True)
    assert "valid_extra" in reg.names()
    assert "broken" not in reg.names()
    # Built-ins still there
    for n in ("claude", "codex", "gemini"):
        assert n in reg.names()


def test_user_config_missing_field_is_skipped(fake_home: Path) -> None:
    """Config without required field (e.g. agent_class) is skipped."""
    user_dir = fake_home / ".consult-mcp" / "agents"
    user_dir.mkdir(parents=True)
    bad = {"name": "incomplete", "command": ["x"], "internal_args": [], "timeout_seconds": 60}
    (user_dir / "incomplete.json").write_text(json.dumps(bad), encoding="utf-8")
    reg = AgentRegistry.load(force=True)
    assert "incomplete" not in reg.names()


def test_user_config_unknown_agent_class_is_skipped(fake_home: Path) -> None:
    """Config pointing to nonexistent agent_class is skipped, doesn't break load."""
    _write_user_config(
        fake_home / ".consult-mcp" / "agents",
        "ghost_class",
        agent_class="consult_mcp.nonexistent.module.GhostAgent",
    )
    reg = AgentRegistry.load(force=True)
    assert "ghost_class" not in reg.names()
    # Built-ins still load
    assert "claude" in reg.names()


# ---- _resolve_class direct ----

def test_resolve_class_returns_subclass() -> None:
    cls = _resolve_class("consult_mcp.agents.claude.ClaudeAgent")
    assert issubclass(cls, BaseCLIAgent)


def test_resolve_class_rejects_non_dotted() -> None:
    with pytest.raises(ValueError, match="dotted path"):
        _resolve_class("ClaudeAgent")


def test_resolve_class_rejects_outside_namespace() -> None:
    """User configs cannot point agent_class at arbitrary third-party modules."""
    with pytest.raises(ValueError, match="outside the allowed namespace"):
        _resolve_class("definitely.not.a.module.X")


def test_resolve_class_rejects_unknown_module_inside_namespace() -> None:
    """Inside the allowed namespace, an unknown module still fails — but with the
    'cannot import module' message coming from importlib."""
    with pytest.raises(ValueError, match="cannot import module"):
        _resolve_class("consult_mcp.agents.does_not_exist.NotAClass")


def test_resolve_class_rejects_unknown_attribute() -> None:
    with pytest.raises(ValueError, match="has no attribute"):
        _resolve_class("consult_mcp.agents.claude.NotAClass")


def test_resolve_class_rejects_non_subclass() -> None:
    """A class inside the allowed namespace that isn't a BaseCLIAgent subclass is rejected."""
    # AgentOutput is a dataclass in the allowed namespace — passes prefix check
    # but fails the subclass check.
    with pytest.raises(ValueError, match="not a BaseCLIAgent subclass"):
        _resolve_class("consult_mcp.agents.base.AgentOutput")


# ---- _validate ----

def test_validate_accepts_well_formed() -> None:
    cfg = {
        "name": "x",
        "command": ["x"],
        "internal_args": [],
        "timeout_seconds": 60,
        "agent_class": "consult_mcp.agents.claude.ClaudeAgent",
    }
    assert _validate("test", cfg) is True


def test_validate_rejects_empty_command() -> None:
    cfg = {
        "name": "x",
        "command": [],
        "internal_args": [],
        "timeout_seconds": 60,
        "agent_class": "consult_mcp.agents.claude.ClaudeAgent",
    }
    assert _validate("test", cfg) is False


def test_validate_rejects_non_list_internal_args() -> None:
    cfg = {
        "name": "x",
        "command": ["x"],
        "internal_args": "--print",  # str, not list
        "timeout_seconds": 60,
        "agent_class": "consult_mcp.agents.claude.ClaudeAgent",
    }
    assert _validate("test", cfg) is False
