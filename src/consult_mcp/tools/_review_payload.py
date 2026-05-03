"""Normalise ``implement`` results into a unified review-routing payload.

`delegate_implementation` chooses between `diff_review` (when a unified diff is
available) and `codereview` (mtime mode or git-error fallback). The schema of
``implement``'s response varies across success/error and git/mtime modes — this
helper isolates the branching from the orchestrator.

See `Docs/internal_contracts.md` for the full table of source fields.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ReviewPayload:
    """What the review stage of ``delegate_implementation`` operates on."""

    diff_text: str | None
    modified_files: list[str] = field(default_factory=list)
    base_path: str | None = None

    @property
    def has_changes(self) -> bool:
        return bool(self.diff_text) or bool(self.modified_files)


def extract_review_payload(impl_result: dict[str, Any], base_path: str) -> ReviewPayload:
    """Normalise an ``implement`` response into a `ReviewPayload`.

    Works for success and error paths, git and mtime modes. Missing fields
    collapse to defaults (no `KeyError`).
    """
    status = impl_result.get("status")
    diff_text: str | None = None
    modified: list[str] = []

    if status == "success":
        diff = impl_result.get("diff") or {}
        # Only present in git mode.
        text = diff.get("text") if isinstance(diff, dict) else None
        if isinstance(text, str) and text.strip():
            diff_text = text
        modified = _collect_files(impl_result, ("files_modified", "files_created"))

    else:  # error or unknown
        partial = impl_result.get("partial_diff") or {}
        if isinstance(partial, dict):
            text = partial.get("diff_text")
            if isinstance(text, str) and text.strip():
                diff_text = text
            modified = _collect_files(partial, ("files_modified", "files_created"))

    return ReviewPayload(
        diff_text=diff_text,
        modified_files=modified,
        base_path=base_path,
    )


def _collect_files(src: dict[str, Any], keys: tuple[str, ...]) -> list[str]:
    seen: list[str] = []
    seen_set: set[str] = set()
    for key in keys:
        value = src.get(key)
        if not isinstance(value, list):
            continue
        for item in value:
            if isinstance(item, str) and item.strip() and item not in seen_set:
                seen.append(item)
                seen_set.add(item)
    return seen


__all__ = ["ReviewPayload", "extract_review_payload"]
