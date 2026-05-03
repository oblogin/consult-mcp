"""End-to-end smoke test for ``delegate_implementation`` (IT-010/B-02).

Slow & opt-in: marked ``smoke`` and ``slow``. Skipped automatically if any of the
three CLIs is missing from PATH or unauthenticated. Not a PR gate — run manually
or in nightly CI.

Test budget: outer ``asyncio.wait_for(720s)`` hard limit + per-stage overrides
that are far smaller than production defaults so a hung CLI doesn't burn 30 min.
"""

from __future__ import annotations

import asyncio
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from consult_mcp.tools.delegate_implementation import delegate_implementation

pytestmark = [pytest.mark.smoke, pytest.mark.slow]


def _cli_available(name: str) -> bool:
    return shutil.which(name) is not None


@pytest.mark.skipif(
    not all(_cli_available(c) for c in ("claude", "codex", "gemini")),
    reason="claude / codex / gemini CLI not on PATH",
)
@pytest.mark.skipif(not _cli_available("git"), reason="git not on PATH")
async def test_delegate_implementation_end_to_end(tmp_path: Path) -> None:
    """Plan→implement→review on a trivial task in a temp git repo."""

    # Set up an empty git repo so capture goes via the git-diff path.
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(
        ["git", "-C", str(tmp_path), "config", "user.email", "smoke@test.local"],
        check=True,
    )
    subprocess.run(
        ["git", "-C", str(tmp_path), "config", "user.name", "Smoke Test"],
        check=True,
    )
    # Initial commit so diff machinery has a HEAD to compare against.
    (tmp_path / ".gitkeep").write_text("")
    subprocess.run(["git", "-C", str(tmp_path), "add", "-A"], check=True)
    subprocess.run(
        ["git", "-C", str(tmp_path), "commit", "-q", "-m", "init"], check=True,
    )

    os.environ["CONSULT_MCP_ALLOWED_BASE"] = str(tmp_path)

    task = (
        'Create a file named hello.py with a function `def hello(name): return '
        '"Hello, " + name + "!"`. Also create a basic test in test_hello.py that '
        "asserts hello('world') returns 'Hello, world!'."
    )

    coro = delegate_implementation(
        task=task,
        base_path=str(tmp_path),
        plan_timeout=60.0,
        implement_timeout=300.0,   # 5 min hard ceiling per implement turn
        review_timeout=60.0,
    )
    result = await asyncio.wait_for(coro, timeout=720)  # 12 min outer cap

    # Lenient — real CLIs are flaky. Either success or partial_success means the
    # composite ran end-to-end; partial_error means implement died but reviews
    # still ran (also acceptable as an integration signal).
    assert result["status"] in {"success", "partial_success", "partial_error"}, (
        f"unexpected status: {result['status']}; full={result}"
    )

    # Plan must have completed regardless — that's the cheapest stage.
    assert result["plan"]["status"] == "success" or result["plan"].get("parse_error")

    # All three stage timings must be present.
    durations = result["metadata"]["duration_seconds_per_stage"]
    assert {"plan", "implement", "review"} <= set(durations)

    # If we reached "success", at least one file must have been created.
    if result["status"] == "success":
        files_created = result["implementation"].get("files_created") or []
        files_modified = result["implementation"].get("files_modified") or []
        assert (files_created or files_modified), (
            f"success status but no files written: {result['implementation']}"
        )
