"""Validate built-in CLI JSON configs (B-03)."""

from __future__ import annotations

import importlib
import importlib.resources
import json

import pytest

from consult_mcp.agents.base import BaseCLIAgent

CONFIG_NAMES = ["claude", "codex", "gemini"]

# Flags that MUST NOT appear in IT-001 internal_args (security invariant).
# These activate file-mutation / sandbox-bypass and belong in IT-002 mutation_args.
FORBIDDEN_MUTATION_FLAGS = {
    "--permission-mode",       # Claude
    "acceptEdits",             # Claude (mutation_mode value)
    "--yolo",                  # Gemini
    "--dangerously-bypass-approvals-and-sandbox",  # Codex
    "--full-auto",             # Codex (alternate bypass)
}


def _load(name: str) -> dict:
    path = importlib.resources.files("consult_mcp") / "conf" / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", CONFIG_NAMES)
def test_config_has_required_fields(name: str) -> None:
    """Every built-in config has all 5 required keys."""
    cfg = _load(name)
    for field in ("name", "command", "internal_args", "timeout_seconds", "agent_class"):
        assert field in cfg, f"{name}.json missing field: {field}"


@pytest.mark.parametrize("name", CONFIG_NAMES)
def test_config_name_matches_filename(name: str) -> None:
    cfg = _load(name)
    assert cfg["name"] == name


@pytest.mark.parametrize("name", CONFIG_NAMES)
def test_config_command_is_nonempty_list(name: str) -> None:
    cfg = _load(name)
    assert isinstance(cfg["command"], list)
    assert len(cfg["command"]) >= 1
    assert all(isinstance(x, str) for x in cfg["command"])


@pytest.mark.parametrize("name", CONFIG_NAMES)
def test_config_internal_args_is_list_of_strings(name: str) -> None:
    cfg = _load(name)
    assert isinstance(cfg["internal_args"], list)
    assert all(isinstance(x, str) for x in cfg["internal_args"])


@pytest.mark.parametrize("name", CONFIG_NAMES)
def test_config_timeout_is_120(name: str) -> None:
    """All built-in configs use the standard 120s timeout."""
    cfg = _load(name)
    assert cfg["timeout_seconds"] == 120


@pytest.mark.parametrize("name", CONFIG_NAMES)
def test_config_no_mutation_flags(name: str) -> None:
    """Security invariant: no mutation/sandbox-bypass flags in IT-001 internal_args."""
    cfg = _load(name)
    flat_args = " ".join(cfg["internal_args"])
    for flag in FORBIDDEN_MUTATION_FLAGS:
        assert flag not in flat_args, (
            f"{name}.json internal_args contains forbidden mutation flag {flag!r}; "
            "these belong in IT-002/C-01 mutation_args, not in base configs"
        )


@pytest.mark.parametrize(
    "name,expected",
    [
        ("claude", "consult_mcp.agents.claude.ClaudeAgent"),
        ("codex", "consult_mcp.agents.codex.CodexAgent"),
        ("gemini", "consult_mcp.agents.gemini.GeminiAgent"),
    ],
)
def test_config_agent_class_resolvable(name: str, expected: str) -> None:
    """agent_class string can be resolved via importlib and is a BaseCLIAgent subclass."""
    cfg = _load(name)
    assert cfg["agent_class"] == expected
    module_path, _, class_name = expected.rpartition(".")
    module = importlib.import_module(module_path)
    cls = getattr(module, class_name)
    assert issubclass(cls, BaseCLIAgent)


def test_specific_internal_args() -> None:
    """Pin the exact internal_args (mutation flags must NOT slip in via accidental edits)."""
    assert _load("claude")["internal_args"] == [
        "--print", "--model", "opus", "--effort", "high",
    ]
    # Codex: `-` tells codex exec to read prompt from stdin (per `codex exec --help`).
    # `-c model_reasoning_effort=high` overrides config.toml to raise reasoning depth.
    assert _load("codex")["internal_args"] == [
        "exec", "-c", "model_reasoning_effort=high", "--json", "-m", "gpt-5.5", "-",
    ]
    # Gemini: --skip-trust enables headless mode in untrusted dirs (NOT a mutation flag);
    # `-p ""` sets non-interactive mode with empty prompt arg, stdin content is appended.
    assert _load("gemini")["internal_args"] == ["--skip-trust", "-m", "gemini-3.1-pro-preview", "-p", ""]
