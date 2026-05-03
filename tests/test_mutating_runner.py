"""Unit tests for mutation_args + cwd in BaseCLIAgent (IT-002/C-01)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from consult_mcp.agents import AgentRegistry, BaseCLIAgent


def _python_argv_print_argv() -> list[str]:
    """argv that prints the full sys.argv it received as JSON."""
    return [
        sys.executable,
        "-c",
        "import sys, json; print(json.dumps(sys.argv[1:]))",
    ]


def _python_argv_print_cwd() -> list[str]:
    return [sys.executable, "-c", "import os; print(os.getcwd())"]


# ---- mutation_args ----

def test_init_accepts_mutation_args() -> None:
    a = BaseCLIAgent(name="x", command=["x"], mutation_args=["--mutate"])
    assert a.mutation_args == ["--mutate"]


def test_init_default_mutation_args_empty() -> None:
    a = BaseCLIAgent(name="x", command=["x"])
    assert a.mutation_args == []


async def test_run_without_allow_mutations_omits_mutation_args() -> None:
    agent = BaseCLIAgent(
        name="echo-argv",
        command=_python_argv_print_argv(),
        internal_args=["--internal"],
        mutation_args=["--MUTATE"],
    )
    out = await agent.run(prompt="ignored")
    # Output is JSON list of argv tail.
    import json as _json
    argv = _json.loads(out.content)
    assert "--internal" in argv
    assert "--MUTATE" not in argv


async def test_run_with_allow_mutations_appends_mutation_args() -> None:
    agent = BaseCLIAgent(
        name="echo-argv",
        command=_python_argv_print_argv(),
        internal_args=["--internal"],
        mutation_args=["--MUTATE"],
    )
    out = await agent.run(prompt="ignored", allow_mutations=True)
    import json as _json
    argv = _json.loads(out.content)
    assert "--internal" in argv
    assert "--MUTATE" in argv
    # Mutation flags appear AFTER internal args.
    assert argv.index("--MUTATE") > argv.index("--internal")


async def test_allow_mutations_with_empty_mutation_args_noop() -> None:
    """allow_mutations=True with no mutation_args is a no-op (doesn't crash)."""
    agent = BaseCLIAgent(
        name="echo-argv",
        command=_python_argv_print_argv(),
        internal_args=["--internal"],
    )
    out = await agent.run(prompt="x", allow_mutations=True)
    import json as _json
    argv = _json.loads(out.content)
    assert "--internal" in argv


# ---- cwd ----

async def test_run_default_cwd_is_inherited(tmp_path: Path) -> None:
    """No cwd → subprocess inherits ours; we don't crash."""
    agent = BaseCLIAgent(name="pwd", command=_python_argv_print_cwd())
    out = await agent.run(prompt="x")
    # Just verify we got a non-empty path. Identity depends on test runner cwd.
    assert out.content.strip()


async def test_run_with_cwd_uses_specified_dir(tmp_path: Path) -> None:
    agent = BaseCLIAgent(name="pwd", command=_python_argv_print_cwd())
    out = await agent.run(prompt="x", cwd=str(tmp_path))
    # Resolved paths should be equal.
    assert Path(out.content.strip()).resolve() == tmp_path.resolve()


# ---- backward compat: IT-001 consult signature unchanged ----

async def test_run_signature_backward_compatible() -> None:
    """Calling .run(prompt) without new kwargs still works (IT-001 callers)."""
    agent = BaseCLIAgent(
        name="passthrough",
        command=[sys.executable, "-c", "import sys; sys.stdout.write(sys.stdin.read())"],
    )
    out = await agent.run(prompt="hello")
    assert out.content == "hello"


# ---- registry reads mutation_args from JSON ----

def test_registry_loads_mutation_args_from_builtin_configs() -> None:
    """Built-in claude/codex/gemini configs include mutation_args; registry reads them."""
    AgentRegistry._instance = None
    reg = AgentRegistry.load(force=True)

    claude = reg.get("claude")
    assert "--permission-mode" in claude.mutation_args
    assert "acceptEdits" in claude.mutation_args

    codex = reg.get("codex")
    assert "--dangerously-bypass-approvals-and-sandbox" in codex.mutation_args

    gemini = reg.get("gemini")
    assert "--yolo" in gemini.mutation_args


def test_registry_handles_missing_mutation_args_field(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Older user configs without mutation_args still load (default: empty)."""
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    user_dir = tmp_path / ".consult-mcp" / "agents"
    user_dir.mkdir(parents=True)
    import json as _json
    (user_dir / "legacy.json").write_text(_json.dumps({
        "name": "legacy",
        "command": ["legacy-bin"],
        "internal_args": [],
        "timeout_seconds": 60,
        "agent_class": "consult_mcp.agents.claude.ClaudeAgent",
    }), encoding="utf-8")

    AgentRegistry._instance = None
    reg = AgentRegistry.load(force=True)
    legacy = reg.get("legacy")
    assert legacy.mutation_args == []


def test_registry_rejects_non_list_mutation_args(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    user_dir = tmp_path / ".consult-mcp" / "agents"
    user_dir.mkdir(parents=True)
    import json as _json
    (user_dir / "bad.json").write_text(_json.dumps({
        "name": "bad",
        "command": ["bin"],
        "internal_args": [],
        "mutation_args": "--not-a-list",
        "timeout_seconds": 60,
        "agent_class": "consult_mcp.agents.claude.ClaudeAgent",
    }), encoding="utf-8")

    AgentRegistry._instance = None
    reg = AgentRegistry.load(force=True)
    assert "bad" not in reg.names()
    # Built-ins still load.
    assert "claude" in reg.names()
