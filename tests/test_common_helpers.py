"""Unit tests for tools/_common.py helpers (IT-002/A-01)."""

from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from consult_mcp import server
from consult_mcp.agents.base import AgentOutput, CLIAgentError
from consult_mcp.tools._common import (
    load_files_into_prompt,
    overall_status,
    parallel_summary,
    run_parallel,
    run_with_persona,
)

# ---- load_files_into_prompt ----

def test_load_single_file(tmp_path: Path) -> None:
    f = tmp_path / "hello.txt"
    f.write_text("hello world", encoding="utf-8")
    result = load_files_into_prompt([str(f)])
    assert "=== " in result
    assert "hello.txt ===" in result
    assert "hello world" in result


def test_load_multiple_files_concatenated_with_separators(tmp_path: Path) -> None:
    a = tmp_path / "a.py"
    b = tmp_path / "b.py"
    a.write_text("aaa", encoding="utf-8")
    b.write_text("bbb", encoding="utf-8")
    result = load_files_into_prompt([str(a), str(b)])
    assert "aaa" in result
    assert "bbb" in result
    # both headers present in order
    a_idx = result.find("a.py")
    b_idx = result.find("b.py")
    assert 0 <= a_idx < b_idx


def test_load_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_files_into_prompt([str(tmp_path / "nonexistent.py")])


def test_load_file_too_large(tmp_path: Path) -> None:
    big = tmp_path / "big.txt"
    big.write_text("x" * 200, encoding="utf-8")
    with pytest.raises(ValueError, match="file_too_large"):
        load_files_into_prompt([str(big)], max_per_file=100)


def test_load_total_too_large(tmp_path: Path) -> None:
    a = tmp_path / "a.txt"
    b = tmp_path / "b.txt"
    a.write_text("x" * 60, encoding="utf-8")
    b.write_text("y" * 60, encoding="utf-8")
    with pytest.raises(ValueError, match="total_too_large"):
        load_files_into_prompt(
            [str(a), str(b)], max_per_file=100, max_total=100
        )


def test_load_directory_treated_as_not_a_file(tmp_path: Path) -> None:
    """Directory path raises FileNotFoundError (only regular files accepted)."""
    sub = tmp_path / "sub"
    sub.mkdir()
    with pytest.raises(FileNotFoundError):
        load_files_into_prompt([str(sub)])


# ---- run_with_persona ----

@pytest.fixture
def mock_registries(monkeypatch: pytest.MonkeyPatch) -> dict:
    fake_persona = MagicMock()
    fake_persona.name = "default"
    fake_persona.system_prompt = "You are helpful."

    fake_personas = MagicMock()
    fake_personas.get = MagicMock(return_value=fake_persona)
    fake_personas.names = MagicMock(return_value=["default", "architect"])

    fake_agent = MagicMock()
    fake_agent.run = AsyncMock(
        return_value=AgentOutput(
            content="42", returncode=0, stdout="42", stderr="",
            duration_seconds=0.05, sanitized_command=["fake"],
        )
    )
    fake_agents = MagicMock()
    fake_agents.get = MagicMock(return_value=fake_agent)
    fake_agents.names = MagicMock(return_value=["claude", "codex", "gemini"])

    monkeypatch.setattr(server, "_AGENTS", fake_agents)
    monkeypatch.setattr(server, "_PERSONAS", fake_personas)

    return {"agent": fake_agent, "personas": fake_personas, "persona": fake_persona}


async def test_run_with_persona_success(mock_registries: dict) -> None:
    result = await run_with_persona("claude", "what?")
    assert result["status"] == "success"
    assert result["agent"] == "claude"
    assert result["persona"] == "default"
    assert result["response"] == "42"
    assert result["metadata"]["duration_seconds"] == 0.05


async def test_run_with_persona_unknown_agent(mock_registries: dict) -> None:
    result = await run_with_persona("ghost", "x")
    assert result["status"] == "error"
    assert result["error"]["type"] == "unknown_agent"


async def test_run_with_persona_unknown_persona_falls_back(
    mock_registries: dict,
) -> None:
    fake_personas = mock_registries["personas"]
    default = mock_registries["persona"]

    def get(name: str):
        if name == "missing":
            raise KeyError(name)
        return default

    fake_personas.get = MagicMock(side_effect=get)
    result = await run_with_persona("claude", "x", persona_name="missing")
    assert result["status"] == "success"
    assert result["persona"] == "default"


async def test_run_with_persona_timeout(mock_registries: dict) -> None:
    mock_registries["agent"].run = AsyncMock(
        side_effect=CLIAgentError("timed out", returncode=None)
    )
    result = await run_with_persona("claude", "x")
    assert result["error"]["type"] == "timeout"


async def test_run_with_persona_cli_error(mock_registries: dict) -> None:
    mock_registries["agent"].run = AsyncMock(
        side_effect=CLIAgentError("crashed", returncode=2, stderr="boom" * 200)
    )
    result = await run_with_persona("claude", "x")
    assert result["error"]["type"] == "cli_error"
    assert result["error"]["returncode"] == 2
    assert len(result["error"]["stderr_excerpt"]) == 500


async def test_run_with_persona_unexpected_exception(mock_registries: dict) -> None:
    mock_registries["agent"].run = AsyncMock(side_effect=RuntimeError("oops"))
    result = await run_with_persona("claude", "x")
    assert result["error"]["type"] == "internal"


async def test_run_with_persona_server_not_initialized(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(server, "_AGENTS", None)
    monkeypatch.setattr(server, "_PERSONAS", None)
    result = await run_with_persona("claude", "x")
    assert result["error"]["type"] == "server_not_initialized"


# ---- run_parallel ----

@pytest.fixture
def mock_registries_parallel(monkeypatch: pytest.MonkeyPatch) -> dict:
    fake_persona = MagicMock()
    fake_persona.name = "default"
    fake_persona.system_prompt = "x"

    fake_personas = MagicMock()
    fake_personas.get = MagicMock(return_value=fake_persona)
    fake_personas.names = MagicMock(return_value=["default"])

    instances: dict[str, MagicMock] = {}
    for name in ("claude", "codex", "gemini"):
        a = MagicMock()
        a.run = AsyncMock(
            return_value=AgentOutput(
                content=f"r-{name}", returncode=0, stdout=f"r-{name}",
                stderr="", duration_seconds=0.01, sanitized_command=[name],
            )
        )
        instances[name] = a

    fake_agents = MagicMock()
    fake_agents.names = MagicMock(return_value=["claude", "codex", "gemini"])
    fake_agents.get = MagicMock(side_effect=lambda n: instances[n])

    monkeypatch.setattr(server, "_AGENTS", fake_agents)
    monkeypatch.setattr(server, "_PERSONAS", fake_personas)

    return {"instances": instances}


async def test_run_parallel_preserves_order(mock_registries_parallel: dict) -> None:
    results = await run_parallel(["gemini", "claude", "codex"], "x")
    assert [r["agent"] for r in results] == ["gemini", "claude", "codex"]


async def test_run_parallel_handles_duplicates(mock_registries_parallel: dict) -> None:
    """Duplicate agents both run; results list has 2 entries with same name."""
    results = await run_parallel(["claude", "claude"], "x")
    assert len(results) == 2
    assert all(r["agent"] == "claude" for r in results)


async def test_run_parallel_mixed_success_failure(
    mock_registries_parallel: dict,
) -> None:
    """One agent fails — others still succeed; list reflects per-agent state."""
    mock_registries_parallel["instances"]["codex"].run = AsyncMock(
        side_effect=CLIAgentError("dead", returncode=2)
    )
    results = await run_parallel(["claude", "codex", "gemini"], "x")
    statuses = [r["status"] for r in results]
    assert statuses == ["success", "error", "success"]


async def test_run_parallel_uses_gather_concurrently(
    mock_registries_parallel: dict,
) -> None:
    """Wall time should be ~max single, not sum (proves asyncio.gather is used)."""
    delay = 0.15

    async def slow_run(prompt, system_prompt=None, timeout=None):
        await asyncio.sleep(delay)
        return AgentOutput(
            content="ok", returncode=0, stdout="ok", stderr="",
            duration_seconds=delay, sanitized_command=[],
        )

    for name in ("claude", "codex", "gemini"):
        mock_registries_parallel["instances"][name].run = slow_run

    import time
    start = time.monotonic()
    results = await run_parallel(["claude", "codex", "gemini"], "x")
    wall = time.monotonic() - start
    # If sequential: 3 * delay = 0.45s. If parallel: ~delay + overhead.
    assert wall < 2 * delay, f"wall={wall:.3f}s — looks sequential not parallel"
    assert all(r["status"] == "success" for r in results)


# ---- parallel_summary / overall_status ----

def test_parallel_summary_counts() -> None:
    results = [
        {"status": "success", "metadata": {"duration_seconds": 0.5}},
        {"status": "error"},
        {"status": "success", "metadata": {"duration_seconds": 1.2}},
    ]
    s = parallel_summary(results, wall_time_seconds=1.5)
    assert s["total"] == 3
    assert s["succeeded"] == 2
    assert s["failed"] == 1
    assert s["wall_time_seconds"] == 1.5
    assert s["max_duration_seconds"] == 1.2


def test_overall_status_all_success() -> None:
    assert overall_status([{"status": "success"}, {"status": "success"}]) == "success"


def test_overall_status_partial() -> None:
    assert overall_status([{"status": "success"}, {"status": "error"}]) == "partial"


def test_overall_status_all_error() -> None:
    assert overall_status([{"status": "error"}, {"status": "error"}]) == "error"


def test_overall_status_empty_is_error() -> None:
    """Empty result list = error (degenerate)."""
    assert overall_status([]) == "error"
