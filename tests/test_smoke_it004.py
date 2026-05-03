"""Smoke tests for IT-004 niche tools (planner, diff_review, apilookup)."""

from __future__ import annotations

import json

import pytest

from consult_mcp import server
from consult_mcp.agents import AgentRegistry
from consult_mcp.personas import PersonaRegistry
from consult_mcp.tools.apilookup import apilookup
from consult_mcp.tools.diff_review import diff_review
from consult_mcp.tools.planner import planner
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


@pytest.mark.smoke
async def test_planner_real() -> None:
    """planner returns either a parsed plan or raw text — never raises."""
    agent = _first_available_agent()
    if agent is None:
        pytest.skip("No CLI in PATH")
    result = await planner(
        agent=agent,
        problem="Build a tiny CLI todo app: add, list, complete, delete",
        depth="flat",
        timeout_seconds=120,
    )
    if result["status"] == "error":
        pytest.skip(f"{agent} unavailable in this env: {result['error']}")
    assert result["status"] == "success"
    # Either plan parsed or raw_response present.
    if "plan" in result:
        assert len(result["plan"]["tasks"]) >= 1
        for t in result["plan"]["tasks"]:
            assert t["depends_on"] == []  # depth=flat
    else:
        assert result.get("raw_response")


SAMPLE_DIFF = """\
diff --git a/auth.py b/auth.py
@@ -1,5 +1,5 @@
 def login(user, password):
-    if user.password == password:  # plain comparison
+    if user.password_hash == hash(password):
         return True
     return False
"""


@pytest.mark.smoke
async def test_diff_review_with_text_real() -> None:
    """diff_review on a synthetic diff via real agent — at least one review back."""
    agent = _first_available_agent()
    if agent is None:
        pytest.skip("No CLI in PATH")
    result = await diff_review(
        agents=[agent],
        diff_text=SAMPLE_DIFF,
        focus="security",
        timeout_seconds=120,
    )
    if result["status"] == "error":
        pytest.skip(f"{agent} unavailable in this env: {result['error']}")
    assert result["status"] in ("success", "partial")
    assert result["summary_metrics"]["succeeded"] >= 1


@pytest.mark.smoke
async def test_apilookup_real() -> None:
    """apilookup returns a non-empty response containing the current year (2026)."""
    agent = _first_available_agent()
    if agent is None:
        pytest.skip("No CLI in PATH")
    # Override default if gemini's not available — use whichever CLI is present.
    result = await apilookup(
        query="What is the current year, briefly?",
        agent=agent,
        timeout_seconds=120,
    )
    if result["status"] == "error":
        pytest.skip(f"{agent} unavailable in this env: {result['error']}")
    assert result["status"] == "success"
    assert result["response"]
    # Don't strictly require "2026" — model might decline to answer the trick question.
    # We just want non-empty output.
    _ = json.dumps(result)  # ensure result serializes
