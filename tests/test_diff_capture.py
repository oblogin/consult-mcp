"""Unit tests for DiffCapture (IT-002/C-03)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from consult_mcp.utils.diff_capture import DiffCapture

GIT_AVAILABLE = shutil.which("git") is not None


def _git_init(repo: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "test@test"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True)
    (repo / "initial.txt").write_text("seed\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(
        ["git", "commit", "-q", "-m", "seed"], cwd=repo,
        env={"GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@test", "PATH": __import__("os").environ.get("PATH", "")},
        check=True,
    )


# ---- mode auto-detection ----

def test_mode_mtime_when_no_git(tmp_path: Path) -> None:
    cap = DiffCapture(tmp_path)
    assert cap.mode == "mtime"


@pytest.mark.skipif(not GIT_AVAILABLE, reason="git not in PATH")
def test_mode_git_when_dot_git_present(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    cap = DiffCapture(tmp_path)
    assert cap.mode == "git"


def test_init_rejects_non_directory(tmp_path: Path) -> None:
    f = tmp_path / "file.txt"
    f.write_text("x")
    with pytest.raises(ValueError):
        DiffCapture(f)


# ---- mtime mode ----

async def test_mtime_modified_files(tmp_path: Path) -> None:
    f = tmp_path / "x.py"
    f.write_text("v1", encoding="utf-8")
    cap = DiffCapture(tmp_path)
    baseline = await cap.baseline()
    # Force mtime change
    import os
    import time
    time.sleep(0.01)
    f.write_text("v2 changed", encoding="utf-8")
    os.utime(f, None)
    diff = await cap.diff(baseline)
    assert diff["mode"] == "mtime"
    assert "x.py" in diff["files_modified"]


async def test_mtime_created_files(tmp_path: Path) -> None:
    cap = DiffCapture(tmp_path)
    baseline = await cap.baseline()
    (tmp_path / "new.py").write_text("hello", encoding="utf-8")
    diff = await cap.diff(baseline)
    assert "new.py" in diff["files_created"]
    assert diff["files_modified"] == []


async def test_mtime_deleted_files(tmp_path: Path) -> None:
    f = tmp_path / "doomed.py"
    f.write_text("rip", encoding="utf-8")
    cap = DiffCapture(tmp_path)
    baseline = await cap.baseline()
    f.unlink()
    diff = await cap.diff(baseline)
    assert "doomed.py" in diff["files_deleted"]


async def test_mtime_excludes_noise_dirs(tmp_path: Path) -> None:
    venv = tmp_path / ".venv"
    venv.mkdir()
    (venv / "junk.py").write_text("x", encoding="utf-8")
    pycache = tmp_path / "__pycache__"
    pycache.mkdir()
    (pycache / "y.pyc").write_text("x", encoding="utf-8")

    cap = DiffCapture(tmp_path)
    baseline = await cap.baseline()
    # Create a noise file in excluded dir; should NOT appear in diff.
    (venv / "more.py").write_text("y", encoding="utf-8")
    # And a real change.
    (tmp_path / "real.py").write_text("real", encoding="utf-8")
    diff = await cap.diff(baseline)
    assert "real.py" in diff["files_created"]
    assert not any("/.venv/" in p or p.startswith(".venv/") for p in diff["files_created"])


# ---- git mode ----

@pytest.mark.skipif(not GIT_AVAILABLE, reason="git not in PATH")
async def test_git_mode_modified_file(tmp_path: Path) -> None:
    _git_init(tmp_path)
    cap = DiffCapture(tmp_path)
    baseline = await cap.baseline()
    (tmp_path / "initial.txt").write_text("changed\n", encoding="utf-8")
    diff = await cap.diff(baseline)
    assert diff["mode"] == "git"
    assert "initial.txt" in diff["files_modified"]
    assert "diff_text" in diff
    assert diff["diff_text_truncated"] is False


@pytest.mark.skipif(not GIT_AVAILABLE, reason="git not in PATH")
async def test_git_mode_created_untracked_file(tmp_path: Path) -> None:
    _git_init(tmp_path)
    cap = DiffCapture(tmp_path)
    baseline = await cap.baseline()
    (tmp_path / "brand_new.py").write_text("hi", encoding="utf-8")
    diff = await cap.diff(baseline)
    assert "brand_new.py" in diff["files_created"]


@pytest.mark.skipif(not GIT_AVAILABLE, reason="git not in PATH")
async def test_git_mode_truncates_huge_diff(tmp_path: Path) -> None:
    _git_init(tmp_path)
    cap = DiffCapture(tmp_path)
    baseline = await cap.baseline()
    # Write 60 KB of changed content.
    (tmp_path / "initial.txt").write_text("X" * 60_000, encoding="utf-8")
    diff = await cap.diff(baseline)
    assert diff["diff_text_truncated"] is True
    assert "diff_text_full_path" in diff
    full = Path(diff["diff_text_full_path"])
    assert full.exists()
    assert full.stat().st_size > 50_000
    full.unlink(missing_ok=True)
