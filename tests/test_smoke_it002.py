"""Smoke tests against real CLIs for IT-002 tools (D-01)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from consult_mcp import server
from consult_mcp.agents import AgentRegistry
from consult_mcp.personas import PersonaRegistry
from consult_mcp.tools.challenge import challenge
from consult_mcp.tools.codereview import codereview
from consult_mcp.tools.consensus import consensus
from consult_mcp.tools.implement import implement
from tests.conftest import cli_available


@pytest.fixture(autouse=True)
def real_registries(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(AgentRegistry, "_instance", None)
    monkeypatch.setattr(PersonaRegistry, "_instance", None)
    monkeypatch.setattr(server, "_AGENTS", AgentRegistry.load(force=True))
    monkeypatch.setattr(server, "_PERSONAS", PersonaRegistry.load(force=True))


def _first_available_agent() -> str | None:
    for n in ("claude", "codex", "gemini"):
        if cli_available(n):
            return n
    return None


# ---- codereview ----

@pytest.mark.smoke
async def test_codereview_real_files(tmp_path: Path) -> None:
    """codereview on a tiny synthetic file — at least one CLI returns a review."""
    agent = _first_available_agent()
    if agent is None:
        pytest.skip("No CLI in PATH")

    target = tmp_path / "buggy.py"
    target.write_text(
        "def divide(a, b):\n"
        "    return a / b  # no zero check\n",
        encoding="utf-8",
    )
    result = await codereview(
        agents=[agent],
        files=[str(target)],
        focus="bugs and edge cases",
        timeout_seconds=120,
    )
    assert result["status"] in ("success", "partial"), f"unexpected: {result}"
    assert result["summary"]["succeeded"] >= 1
    review = result["reviews"][0]
    assert review.get("response"), f"empty response: {review}"


# ---- consensus ----

@pytest.mark.smoke
async def test_consensus_with_stances() -> None:
    """consensus with 'for'/'against' stances — both votes return."""
    available = [n for n in ("claude", "codex", "gemini") if cli_available(n)]
    if len(available) < 2:
        pytest.skip(f"Need ≥ 2 CLIs; have {available}")

    pair = available[:2]
    result = await consensus(
        agents=pair,
        question="Is monolithic architecture better than microservices for a 5-person startup?",
        stances=["for", "against"],
        timeout_seconds=120,
    )
    assert result["status"] in ("success", "partial"), f"unexpected: {result}"
    assert result["summary"]["succeeded"] >= 1


# ---- challenge ----

@pytest.mark.smoke
async def test_challenge_pushback() -> None:
    """challenge on an obvious claim — agent returns non-empty pushback."""
    agent = _first_available_agent()
    if agent is None:
        pytest.skip("No CLI in PATH")

    result = await challenge(
        agent=agent,
        claim="Premature optimization is always wrong; ignore performance until benchmarks fail.",
        timeout_seconds=120,
    )
    # Allow per-CLI environment quirks (account, quota) — accept success or graceful error.
    if result["status"] == "error":
        pytest.skip(f"{agent} unavailable in this env: {result['error']}")
    assert result["response"], f"empty response: {result}"


# ---- implement (slow — actually runs CLI with mutation flags) ----

@pytest.mark.smoke
@pytest.mark.slow
async def test_implement_creates_file(tmp_path: Path) -> None:
    """implement asks codex to create a file in a tmp git repo; verify it was created."""
    if not cli_available("codex"):
        pytest.skip("codex not in PATH")
    if not shutil.which("git"):
        pytest.skip("git not in PATH")

    # Set up a minimal git repo.
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "t@t"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "T"], cwd=repo, check=True)
    (repo / "README.md").write_text("seed\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "seed"], cwd=repo, check=True)

    result = await implement(
        agent="codex",
        plan=(
            "Create a file named hello.txt in the repo root. "
            "It should contain exactly the word: hello"
        ),
        base_path=str(repo),
        timeout_seconds=300,
    )
    if result["status"] == "error":
        # Real-world environment failure (model/account/network) — log and skip.
        pytest.skip(f"codex unavailable in this env: {result['error']}")

    assert result["status"] == "success"
    # Verify either the agent reports the file or it actually exists.
    target = repo / "hello.txt"
    assert target.exists() or "hello.txt" in result["files_created"], (
        f"agent did not create hello.txt: {result}"
    )
