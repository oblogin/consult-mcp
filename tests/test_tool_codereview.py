"""Unit tests for ``codereview`` MCP tool (IT-002/A-02)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from consult_mcp import server
from consult_mcp.agents.base import AgentOutput, CLIAgentError
from consult_mcp.tools.codereview import codereview


@pytest.fixture
def mock_registries(monkeypatch: pytest.MonkeyPatch) -> dict:
    fake_persona = MagicMock()
    fake_persona.name = "reviewer"
    fake_persona.system_prompt = "You are a strict reviewer."

    fake_personas = MagicMock()
    fake_personas.get = MagicMock(return_value=fake_persona)
    fake_personas.names = MagicMock(return_value=["default", "reviewer"])

    instances: dict[str, MagicMock] = {}
    for name in ("claude", "codex", "gemini"):
        a = MagicMock()
        a.run = AsyncMock(
            return_value=AgentOutput(
                content=f"finding from {name}", returncode=0,
                stdout="", stderr="", duration_seconds=0.05, sanitized_command=[name],
            )
        )
        instances[name] = a

    fake_agents = MagicMock()
    fake_agents.names = MagicMock(return_value=["claude", "codex", "gemini"])
    fake_agents.get = MagicMock(side_effect=lambda n: instances[n])

    monkeypatch.setattr(server, "_AGENTS", fake_agents)
    monkeypatch.setattr(server, "_PERSONAS", fake_personas)

    return {"instances": instances, "persona": fake_persona}


# ---- happy path ----

async def test_codereview_success_two_agents(
    mock_registries: dict, tmp_path: Path,
) -> None:
    f = tmp_path / "code.py"
    f.write_text("def foo(): pass\n", encoding="utf-8")
    result = await codereview(
        agents=["claude", "gemini"], files=[str(f)], focus="bugs",
    )
    assert result["status"] == "success"
    assert len(result["reviews"]) == 2
    assert result["summary"]["succeeded"] == 2
    for review in result["reviews"]:
        assert review["status"] == "success"
        assert "response" in review
        # A-03 will populate findings; A-02 ships placeholder None.
        assert "findings" in review and review["findings"] is None


async def test_codereview_uses_reviewer_persona(
    mock_registries: dict, tmp_path: Path,
) -> None:
    """codereview must call agents with persona='reviewer' (hardcoded)."""
    f = tmp_path / "x.py"
    f.write_text("x = 1", encoding="utf-8")
    await codereview(agents=["claude"], files=[str(f)])
    # Verify persona resolution was for 'reviewer'.
    mock_registries["instances"]["claude"].run.assert_awaited_once()
    kwargs = mock_registries["instances"]["claude"].run.await_args.kwargs
    assert kwargs["system_prompt"] == "You are a strict reviewer."


async def test_codereview_focus_in_prompt(
    mock_registries: dict, tmp_path: Path,
) -> None:
    f = tmp_path / "x.py"
    f.write_text("y = 2", encoding="utf-8")
    await codereview(agents=["claude"], files=[str(f)], focus="security audit")
    prompt = mock_registries["instances"]["claude"].run.await_args.kwargs["prompt"]
    assert "security audit" in prompt
    assert "y = 2" in prompt


async def test_codereview_empty_focus_uses_default(
    mock_registries: dict, tmp_path: Path,
) -> None:
    f = tmp_path / "x.py"
    f.write_text("x", encoding="utf-8")
    await codereview(agents=["claude"], files=[str(f)], focus="")
    prompt = mock_registries["instances"]["claude"].run.await_args.kwargs["prompt"]
    assert "general quality and bugs" in prompt


# ---- validation errors ----

async def test_codereview_empty_agents(mock_registries: dict, tmp_path: Path) -> None:
    f = tmp_path / "x.py"
    f.write_text("x", encoding="utf-8")
    result = await codereview(agents=[], files=[str(f)])
    assert result["status"] == "error"
    assert result["error"]["type"] == "empty_input"


async def test_codereview_empty_files(mock_registries: dict) -> None:
    result = await codereview(agents=["claude"], files=[])
    assert result["status"] == "error"
    assert result["error"]["type"] == "empty_input"


async def test_codereview_file_not_found(mock_registries: dict, tmp_path: Path) -> None:
    result = await codereview(
        agents=["claude"], files=[str(tmp_path / "missing.py")],
    )
    assert result["status"] == "error"
    assert result["error"]["type"] == "file_not_found"


async def test_codereview_file_too_large(
    mock_registries: dict, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    f = tmp_path / "huge.txt"
    f.write_text("x" * 200_000, encoding="utf-8")
    result = await codereview(agents=["claude"], files=[str(f)])
    assert result["status"] == "error"
    assert result["error"]["type"] == "file_too_large"


async def test_codereview_server_not_initialized(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    monkeypatch.setattr(server, "_AGENTS", None)
    monkeypatch.setattr(server, "_PERSONAS", None)
    f = tmp_path / "x.py"
    f.write_text("x", encoding="utf-8")
    result = await codereview(agents=["claude"], files=[str(f)])
    assert result["error"]["type"] == "server_not_initialized"


# ---- partial / all-fail propagation ----

async def test_codereview_partial_failure(
    mock_registries: dict, tmp_path: Path,
) -> None:
    """One agent fails → status=partial, others still in reviews list."""
    mock_registries["instances"]["codex"].run = AsyncMock(
        side_effect=CLIAgentError("crashed", returncode=2, stderr="boom")
    )
    f = tmp_path / "x.py"
    f.write_text("x", encoding="utf-8")
    result = await codereview(
        agents=["claude", "codex", "gemini"], files=[str(f)],
    )
    assert result["status"] == "partial"
    assert result["summary"]["succeeded"] == 2
    assert result["summary"]["failed"] == 1
    codex_entry = next(r for r in result["reviews"] if r.get("agent") == "codex")
    assert codex_entry["status"] == "error"


async def test_codereview_all_fail(
    mock_registries: dict, tmp_path: Path,
) -> None:
    for name in ("claude", "gemini"):
        mock_registries["instances"][name].run = AsyncMock(
            side_effect=CLIAgentError("dead", returncode=1)
        )
    f = tmp_path / "x.py"
    f.write_text("x", encoding="utf-8")
    result = await codereview(agents=["claude", "gemini"], files=[str(f)])
    assert result["status"] == "error"
    assert result["summary"]["succeeded"] == 0


async def test_codereview_passes_files_in_separator_format(
    mock_registries: dict, tmp_path: Path,
) -> None:
    """Multiple files appear in prompt with '=== <path> ===' separators (from _common)."""
    a = tmp_path / "alpha.py"
    b = tmp_path / "beta.py"
    a.write_text("alpha content", encoding="utf-8")
    b.write_text("beta content", encoding="utf-8")
    await codereview(agents=["claude"], files=[str(a), str(b)])
    prompt = mock_registries["instances"]["claude"].run.await_args.kwargs["prompt"]
    assert "alpha.py ===" in prompt
    assert "beta.py ===" in prompt
    assert "alpha content" in prompt
    assert "beta content" in prompt
