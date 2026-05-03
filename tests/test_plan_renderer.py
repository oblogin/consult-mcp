"""Tests for ``_plan_renderer.render_plan_to_markdown`` (IT-010/A-01)."""

from __future__ import annotations

from consult_mcp.tools._plan_renderer import render_plan_to_markdown


def test_renders_tree_with_three_tasks() -> None:
    plan = {
        "summary": "build a healthz endpoint",
        "tasks": [
            {"id": "T1", "title": "Add Pydantic model", "depends_on": [], "estimated_size": "XS"},
            {"id": "T2", "title": "Wire route", "depends_on": ["T1"], "estimated_size": "S"},
            {"id": "T3", "title": "Add unit test", "depends_on": ["T2"], "estimated_size": "S"},
        ],
    }
    md = render_plan_to_markdown(plan)
    assert md.startswith("# Implementation plan")
    assert "> Decompose: build a healthz endpoint" in md
    assert "### T1 — Add Pydantic model (size: XS)" in md
    assert "### T2 — Wire route (size: S)" in md
    assert "- depends_on: T1" in md
    assert "- depends_on: —" in md  # T1 has empty deps


def test_empty_tasks_yields_no_tasks_marker() -> None:
    md = render_plan_to_markdown({"tasks": []})
    assert "_No tasks emitted by planner._" in md
    assert md.startswith("# Implementation plan")


def test_unknown_size_falls_back_to_question_mark() -> None:
    plan = {"tasks": [{"id": "T1", "title": "x", "depends_on": []}]}
    md = render_plan_to_markdown(plan)
    assert "(size: ?)" in md


def test_wrapped_plan_shape_parses() -> None:
    """Both ``{tasks:[...]}`` and ``{plan:{tasks:[...]}}`` are accepted."""
    bare = {"tasks": [{"id": "T1", "title": "alpha"}]}
    wrapped = {"plan": {"tasks": [{"id": "T1", "title": "alpha"}]}}
    assert render_plan_to_markdown(bare) == render_plan_to_markdown(wrapped)


def test_invalid_task_entries_are_skipped() -> None:
    plan = {
        "tasks": [
            {"id": "T1", "title": "good"},
            {"id": "", "title": "bad-id"},        # skipped
            "not-a-dict",                          # skipped
            {"title": "no-id"},                    # skipped
            {"id": "T5", "title": ""},             # skipped
        ],
    }
    md = render_plan_to_markdown(plan)
    assert "T1" in md
    assert "bad-id" not in md
    assert "no-id" not in md
    # T5 row would only appear if we accepted it; ensure no orphan size line.
    assert md.count("### ") == 1
