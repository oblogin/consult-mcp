"""Tests for ``_review_payload.extract_review_payload`` (IT-010/A-02)."""

from __future__ import annotations

from consult_mcp.tools._review_payload import extract_review_payload


def test_success_git_mode_extracts_diff_text() -> None:
    impl = {
        "status": "success",
        "mode": "git",
        "diff": {"text": "diff --git a/x b/x\n@@ -1 +1 @@", "stat": "1 file", "truncated": False},
        "files_modified": ["x"],
        "files_created": [],
        "files_deleted": [],
    }
    p = extract_review_payload(impl, base_path="/repo")
    assert p.diff_text and "diff --git" in p.diff_text
    assert p.modified_files == ["x"]
    assert p.has_changes


def test_success_mtime_mode_no_diff_text_but_files() -> None:
    impl = {
        "status": "success",
        "mode": "mtime",
        "files_modified": ["a.py", "b.py"],
        "files_created": ["c.py"],
        "files_deleted": [],
    }
    p = extract_review_payload(impl, base_path="/repo")
    assert p.diff_text is None
    assert p.modified_files == ["a.py", "b.py", "c.py"]


def test_error_with_partial_diff_git_mode() -> None:
    impl = {
        "status": "error",
        "error": {"type": "cli_error", "message": "agent timed out"},
        "partial_diff": {
            "mode": "git",
            "diff_text": "partial diff content",
            "files_modified": ["f.py"],
            "files_created": [],
        },
    }
    p = extract_review_payload(impl, base_path="/repo")
    assert p.diff_text == "partial diff content"
    assert p.modified_files == ["f.py"]


def test_error_with_partial_diff_mtime_mode() -> None:
    impl = {
        "status": "error",
        "partial_diff": {"mode": "mtime", "files_modified": ["only.py"]},
    }
    p = extract_review_payload(impl, base_path="/repo")
    assert p.diff_text is None
    assert p.modified_files == ["only.py"]


def test_empty_impl_result_yields_empty_payload() -> None:
    p = extract_review_payload({"status": "error"}, base_path="/repo")
    assert p.diff_text is None
    assert p.modified_files == []
    assert not p.has_changes


def test_duplicates_deduplicated_preserving_order() -> None:
    impl = {
        "status": "success",
        "mode": "mtime",
        "files_modified": ["a", "b", "a"],
        "files_created": ["b", "c"],
        "files_deleted": [],
    }
    p = extract_review_payload(impl, base_path="/repo")
    assert p.modified_files == ["a", "b", "c"]
