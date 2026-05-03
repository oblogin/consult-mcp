"""Unit tests for ``implement`` MCP tool (IT-002/C-02)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from consult_mcp import server
from consult_mcp.agents.base import AgentOutput, CLIAgentError
from consult_mcp.tools.implement import implement


@pytest.fixture
def mock_registries(monkeypatch: pytest.MonkeyPatch) -> dict:
    fake_personas = MagicMock()
    fake_personas.names = MagicMock(return_value=["default"])
    fake_personas.get = MagicMock()

    fake_agent = MagicMock()
    fake_agent.run = AsyncMock(
        return_value=AgentOutput(
            content="changed file foo.py",
            returncode=0, stdout="", stderr="",
            duration_seconds=2.0, sanitized_command=["claude"],
        )
    )
    fake_agents = MagicMock()
    fake_agents.get = MagicMock(return_value=fake_agent)
    fake_agents.names = MagicMock(return_value=["claude", "codex", "gemini"])

    monkeypatch.setattr(server, "_AGENTS", fake_agents)
    monkeypatch.setattr(server, "_PERSONAS", fake_personas)
    # implement now requires an explicit allowlist or unrestricted opt-in; tests use
    # tmp_path-based base_paths that aren't on a real allowlist, so opt in.
    monkeypatch.setenv("CONSULT_MCP_ALLOW_UNRESTRICTED_BASE", "1")

    return {"agent": fake_agent, "personas": fake_personas}


# ---- happy path: mtime mode ----

async def test_implement_mtime_mode_success(
    mock_registries: dict, tmp_path: Path,
) -> None:
    """Non-git base_path → mtime mode, no diff text."""
    # Simulate the agent creating a file mid-run.
    target = tmp_path / "foo.py"

    async def fake_run(prompt: str, system_prompt=None, timeout=None, cwd=None, allow_mutations=False):
        target.write_text("def foo(): pass\n", encoding="utf-8")
        return AgentOutput(
            content="created foo.py", returncode=0, stdout="", stderr="",
            duration_seconds=0.5, sanitized_command=[],
        )

    mock_registries["agent"].run = fake_run

    result = await implement(
        agent="claude",
        plan="Create foo.py with a no-op function.",
        base_path=str(tmp_path),
    )
    assert result["status"] == "success"
    assert result["mode"] == "mtime"
    assert "foo.py" in result["files_created"]
    # mtime mode does NOT have diff text.
    assert "diff" not in result


async def test_implement_passes_allow_mutations_true(
    mock_registries: dict, tmp_path: Path,
) -> None:
    """allow_mutations=True must be forwarded to agent.run()."""
    await implement(agent="claude", plan="x", base_path=str(tmp_path))
    kwargs = mock_registries["agent"].run.await_args.kwargs
    assert kwargs["allow_mutations"] is True
    # cwd is forwarded as the resolved base_path.
    assert kwargs["cwd"] == str(tmp_path.resolve())


async def test_implement_includes_constraints_in_prompt(
    mock_registries: dict, tmp_path: Path,
) -> None:
    await implement(
        agent="claude",
        plan="Add foo.",
        base_path=str(tmp_path),
        constraints="Don't touch tests/.",
    )
    prompt = mock_registries["agent"].run.await_args.kwargs["prompt"]
    assert "Don't touch tests/" in prompt
    assert "Add foo." in prompt


# ---- validation ----

async def test_implement_unknown_agent(mock_registries: dict, tmp_path: Path) -> None:
    result = await implement(agent="ghost", plan="x", base_path=str(tmp_path))
    assert result["error"]["type"] == "unknown_agent"


async def test_implement_empty_plan(mock_registries: dict, tmp_path: Path) -> None:
    result = await implement(agent="claude", plan="   ", base_path=str(tmp_path))
    assert result["error"]["type"] == "empty_input"


async def test_implement_base_path_not_found(mock_registries: dict, tmp_path: Path) -> None:
    result = await implement(
        agent="claude", plan="x", base_path=str(tmp_path / "nonexistent"),
    )
    assert result["error"]["type"] == "base_path_not_found"


async def test_implement_base_path_not_dir(mock_registries: dict, tmp_path: Path) -> None:
    f = tmp_path / "afile.txt"
    f.write_text("x", encoding="utf-8")
    result = await implement(agent="claude", plan="x", base_path=str(f))
    assert result["error"]["type"] == "base_path_not_dir"


async def test_implement_server_not_initialized(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    monkeypatch.setattr(server, "_AGENTS", None)
    monkeypatch.setattr(server, "_PERSONAS", None)
    result = await implement(agent="claude", plan="x", base_path=str(tmp_path))
    assert result["error"]["type"] == "server_not_initialized"


# ---- partial diff on agent failure ----

async def test_implement_captures_partial_diff_on_agent_error(
    mock_registries: dict, tmp_path: Path,
) -> None:
    """If agent fails mid-run, files it touched should still be captured."""
    target = tmp_path / "half.py"

    async def failing_run(prompt: str, system_prompt=None, timeout=None, cwd=None, allow_mutations=False):
        target.write_text("partial work\n", encoding="utf-8")
        raise CLIAgentError("crashed", returncode=2, stderr="boom")

    mock_registries["agent"].run = failing_run

    result = await implement(
        agent="claude",
        plan="touch half.py",
        base_path=str(tmp_path),
    )
    assert result["status"] == "error"
    assert result["error"]["type"] == "cli_error"
    assert "partial_diff" in result
    assert "half.py" in result["partial_diff"]["files_created"]
