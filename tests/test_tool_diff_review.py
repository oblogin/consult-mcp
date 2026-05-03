"""Unit tests for diff_review + git_loader (IT-004/B-01 + B-02)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from consult_mcp import server
from consult_mcp.agents.base import AgentOutput
from consult_mcp.tools.diff_review import diff_review
from consult_mcp.utils.git_loader import load_diff_from_git

GIT_AVAILABLE = shutil.which("git") is not None


@pytest.fixture
def mock_registries(monkeypatch: pytest.MonkeyPatch) -> dict:
    fake_persona = MagicMock()
    fake_persona.name = "reviewer"
    fake_persona.system_prompt = "Review."

    fake_personas = MagicMock()
    fake_personas.get = MagicMock(return_value=fake_persona)
    fake_personas.names = MagicMock(return_value=["default", "reviewer"])

    instances: dict[str, MagicMock] = {}
    for name in ("claude", "codex", "gemini"):
        a = MagicMock()
        a.run = AsyncMock(return_value=AgentOutput(
            content=f"review from {name}", returncode=0, stdout="", stderr="",
            duration_seconds=0.05, sanitized_command=[name],
        ))
        instances[name] = a

    fake_agents = MagicMock()
    fake_agents.names = MagicMock(return_value=["claude", "codex", "gemini"])
    fake_agents.get = MagicMock(side_effect=lambda n: instances[n])

    monkeypatch.setattr(server, "_AGENTS", fake_agents)
    monkeypatch.setattr(server, "_PERSONAS", fake_personas)
    return {"instances": instances}


SAMPLE_DIFF = """\
diff --git a/foo.py b/foo.py
index abc..def 100644
--- a/foo.py
+++ b/foo.py
@@ -1,3 +1,3 @@
-def foo(): return 1
+def foo(): return 2
 # unchanged
 # unchanged
"""


# ---- diff_review with raw text ----

async def test_diff_review_with_diff_text(mock_registries: dict) -> None:
    result = await diff_review(
        agents=["claude", "gemini"],
        diff_text=SAMPLE_DIFF,
        focus="regressions",
    )
    assert result["status"] == "success"
    assert len(result["reviews"]) == 2


async def test_diff_review_uses_reviewer_persona(mock_registries: dict) -> None:
    await diff_review(agents=["claude"], diff_text=SAMPLE_DIFF)
    kwargs = mock_registries["instances"]["claude"].run.await_args.kwargs
    assert kwargs["system_prompt"] == "Review."


async def test_diff_review_focus_in_prompt(mock_registries: dict) -> None:
    await diff_review(
        agents=["claude"], diff_text=SAMPLE_DIFF, focus="security implications",
    )
    prompt = mock_registries["instances"]["claude"].run.await_args.kwargs["prompt"]
    assert "security implications" in prompt
    assert "diff --git a/foo.py" in prompt


async def test_diff_review_empty_focus_uses_default(mock_registries: dict) -> None:
    await diff_review(agents=["claude"], diff_text=SAMPLE_DIFF)
    prompt = mock_registries["instances"]["claude"].run.await_args.kwargs["prompt"]
    assert "risks, regressions, breaking changes" in prompt


# ---- diff_review validation ----

async def test_diff_review_empty_agents(mock_registries: dict) -> None:
    result = await diff_review(agents=[], diff_text=SAMPLE_DIFF)
    assert result["error"]["type"] == "empty_input"


async def test_diff_review_neither_input_provided(mock_registries: dict) -> None:
    result = await diff_review(agents=["claude"])
    assert result["error"]["type"] == "missing_input"


async def test_diff_review_both_inputs_provided(mock_registries: dict) -> None:
    result = await diff_review(
        agents=["claude"], diff_text=SAMPLE_DIFF, git_ref="HEAD~1..HEAD",
    )
    assert result["error"]["type"] == "mutually_exclusive"


async def test_diff_review_git_ref_without_cwd(mock_registries: dict) -> None:
    result = await diff_review(agents=["claude"], git_ref="HEAD~1..HEAD")
    assert result["error"]["type"] == "missing_cwd"


async def test_diff_review_empty_diff_text_returns_no_changes(
    mock_registries: dict,
) -> None:
    """Empty diff → success with no agent invocations (the diff is the no-change case)."""
    result = await diff_review(agents=["claude"], diff_text="   \n")
    assert result["status"] == "success"
    assert result["reviews"] == []
    mock_registries["instances"]["claude"].run.assert_not_awaited()


async def test_diff_review_server_not_initialized(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(server, "_AGENTS", None)
    monkeypatch.setattr(server, "_PERSONAS", None)
    result = await diff_review(agents=["claude"], diff_text=SAMPLE_DIFF)
    assert result["error"]["type"] == "server_not_initialized"


# ---- git_loader (B-01) ----

async def test_loader_cwd_does_not_exist() -> None:
    with pytest.raises(RuntimeError, match="cwd does not exist"):
        await load_diff_from_git("HEAD", cwd="/nonexistent_xyz_path_zzz")


async def test_loader_cwd_not_a_directory(tmp_path: Path) -> None:
    f = tmp_path / "afile.txt"
    f.write_text("x")
    with pytest.raises(RuntimeError, match="not a directory"):
        await load_diff_from_git("HEAD", cwd=str(f))


@pytest.mark.skipif(not GIT_AVAILABLE, reason="git not in PATH")
async def test_loader_not_a_git_repo(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="not a git repository"):
        await load_diff_from_git("HEAD", cwd=str(tmp_path))


@pytest.mark.skipif(not GIT_AVAILABLE, reason="git not in PATH")
async def test_loader_returns_diff_for_real_repo(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "t@t"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "T"], cwd=repo, check=True)
    (repo / "x.txt").write_text("v1\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "seed"], cwd=repo, check=True)
    # Modify and re-stage to make `git diff --cached` produce something.
    (repo / "x.txt").write_text("v2 different\n", encoding="utf-8")

    diff = await load_diff_from_git("HEAD", cwd=str(repo))
    assert "x.txt" in diff
    assert "v1" in diff or "v2" in diff


@pytest.mark.skipif(not GIT_AVAILABLE, reason="git not in PATH")
async def test_loader_truncates_huge_diff(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "t@t"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "T"], cwd=repo, check=True)
    (repo / "big.txt").write_text("A\n" * 50, encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "seed"], cwd=repo, check=True)
    (repo / "big.txt").write_text("B" * 5000, encoding="utf-8")
    diff = await load_diff_from_git("HEAD", cwd=str(repo), max_size=1000)
    assert "truncated" in diff
    assert "full diff was" in diff


# ---- diff_review with real git_ref (smoke-ish but cheap) ----

@pytest.mark.skipif(not GIT_AVAILABLE, reason="git not in PATH")
async def test_diff_review_with_git_ref(
    mock_registries: dict, tmp_path: Path,
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "t@t"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "T"], cwd=repo, check=True)
    (repo / "x.txt").write_text("v1\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "seed"], cwd=repo, check=True)
    (repo / "x.txt").write_text("v2\n", encoding="utf-8")

    result = await diff_review(
        agents=["claude"],
        git_ref="HEAD",
        cwd=str(repo),
    )
    assert result["status"] == "success"
    assert len(result["reviews"]) == 1


@pytest.mark.skipif(not GIT_AVAILABLE, reason="git not in PATH")
async def test_diff_review_unknown_ref_returns_git_error(
    mock_registries: dict, tmp_path: Path,
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "t@t"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "T"], cwd=repo, check=True)
    (repo / "x.txt").write_text("v1\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "seed"], cwd=repo, check=True)

    result = await diff_review(
        agents=["claude"],
        git_ref="this-ref-does-not-exist",
        cwd=str(repo),
    )
    assert result["status"] == "error"
    assert result["error"]["type"] == "git_error"
