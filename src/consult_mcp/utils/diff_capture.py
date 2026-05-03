"""Capture file changes made by an agent inside a working directory.

Two modes, auto-detected on construction:

- **git mode** (``.git/`` exists): unified diff via ``git diff``, plus untracked-file
  detection via ``git ls-files --others``. Provides full diff text.
- **mtime mode** (no git): snapshots ``(path, mtime_ns, size)`` for each file before
  and after the agent runs. Detects created / modified / deleted files but cannot
  produce a unified diff.

Used by the ``implement`` tool to surface what the agent actually changed in
``base_path``. Failures during git invocation downgrade the capture to mtime mode
with a warning.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path

log = logging.getLogger("consult_mcp.utils.diff_capture")

DIFF_TEXT_LIMIT_BYTES = 50_000  # 50 KB cap for diff_text in result; full saved to disk

EXCLUDED_DIRS = {".git", "__pycache__", ".venv", "venv", "node_modules", "dist", "build"}
EXCLUDED_FILE_SUFFIXES = {".pyc"}
EXCLUDED_FILE_NAMES = {".DS_Store", "Thumbs.db"}


@dataclass
class _MtimeBaseline:
    """Snapshot of (path → (mtime_ns, size)) used by mtime mode."""

    files: dict[str, tuple[int, int]] = field(default_factory=dict)


class DiffCapture:
    """Capture changes made inside ``base_path`` between baseline and diff calls."""

    def __init__(self, base_path: str | Path) -> None:
        self.base_path = Path(base_path).resolve()
        if not self.base_path.is_dir():
            raise ValueError(f"base_path is not a directory: {self.base_path}")
        # Auto-detect mode.
        self.mode = "git" if (self.base_path / ".git").is_dir() else "mtime"
        log.debug("DiffCapture mode=%s base_path=%s", self.mode, self.base_path)

    # ---- public API ----

    async def baseline(self) -> object:
        """Snapshot the current state. Pass the returned value to ``diff()`` later."""
        if self.mode == "git":
            try:
                return await self._git_baseline()
            except RuntimeError as exc:
                log.warning("git baseline failed (%s); falling back to mtime mode", exc)
                self.mode = "mtime"
        return await asyncio.to_thread(self._mtime_baseline)

    async def diff(self, baseline: object) -> dict:
        """Compare current state against ``baseline``; return changes summary."""
        if self.mode == "git" and isinstance(baseline, str):
            try:
                return await self._git_diff(baseline)
            except RuntimeError as exc:
                log.warning("git diff failed (%s); falling back to mtime mode", exc)
                self.mode = "mtime"
                # Take a fresh mtime baseline = empty (we lost the original); best-effort.
                return await asyncio.to_thread(self._mtime_diff, _MtimeBaseline())
        if not isinstance(baseline, _MtimeBaseline):
            # Mode shifted between calls; treat as empty baseline.
            baseline = _MtimeBaseline()
        return await asyncio.to_thread(self._mtime_diff, baseline)

    # ---- git mode ----

    async def _git_baseline(self) -> str:
        """Return a sha-like identifier representing current worktree state.

        Tries ``git stash create -u`` (which produces a sha without modifying worktree).
        Falls back to ``git rev-parse HEAD`` if worktree is clean.
        """
        sha, _ = await self._git_run(["stash", "create", "-u"])
        sha = sha.strip()
        if sha:
            return sha
        # Empty stash = clean worktree → use HEAD.
        head, _ = await self._git_run(["rev-parse", "HEAD"])
        return head.strip()

    async def _git_diff(self, baseline: str) -> dict:
        """Compute diff against baseline sha."""
        # Tracked file changes.
        name_status, _ = await self._git_run(
            ["diff", "--name-status", baseline, "--"],
        )
        files_modified: list[str] = []
        files_created: list[str] = []
        files_deleted: list[str] = []
        for line in name_status.splitlines():
            line = line.strip()
            if not line:
                continue
            parts = line.split("\t", 1)
            if len(parts) != 2:
                continue
            tag, path = parts
            if tag == "M":
                files_modified.append(path)
            elif tag == "A":
                files_created.append(path)
            elif tag == "D":
                files_deleted.append(path)
            else:
                # R = rename, C = copy — treat both as modified for our purposes.
                files_modified.append(path.split("\t")[-1])

        # Currently-untracked files (not in name-status above).
        untracked, _ = await self._git_run(
            ["ls-files", "--others", "--exclude-standard"],
        )
        for path in untracked.splitlines():
            path = path.strip()
            if path and path not in files_created:
                files_created.append(path)

        # Diff text + stat (clamped if huge).
        diff_text, _ = await self._git_run(["diff", baseline])
        diff_stat, _ = await self._git_run(["diff", "--stat", baseline])

        truncated = False
        full_path: str | None = None
        if len(diff_text.encode("utf-8")) > DIFF_TEXT_LIMIT_BYTES:
            truncated = True
            full_path = self._spill_to_disk(diff_text)
            diff_text = diff_text.encode("utf-8")[:DIFF_TEXT_LIMIT_BYTES].decode("utf-8", errors="replace")

        result: dict = {
            "mode": "git",
            "files_modified": sorted(set(files_modified)),
            "files_created": sorted(set(files_created)),
            "files_deleted": sorted(set(files_deleted)),
            "diff_text": diff_text,
            "diff_stat": diff_stat,
            "diff_text_truncated": truncated,
        }
        if full_path:
            result["diff_text_full_path"] = full_path
        return result

    async def _git_run(self, args: list[str]) -> tuple[str, str]:
        """Run ``git <args>`` in base_path and return (stdout, stderr). Raises on failure."""
        proc = await asyncio.create_subprocess_exec(
            "git", *args,
            cwd=str(self.base_path),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout_bytes, stderr_bytes = await proc.communicate()
        stdout = stdout_bytes.decode("utf-8", errors="replace")
        stderr = stderr_bytes.decode("utf-8", errors="replace")
        if proc.returncode != 0:
            raise RuntimeError(
                f"git {args[0]} failed (rc={proc.returncode}): {stderr.strip()[:200]}"
            )
        return stdout, stderr

    @staticmethod
    def _spill_to_disk(diff_text: str) -> str:
        """Write the full diff to ~/.consult-mcp/diffs/<timestamp>.patch and return the path."""
        out_dir = Path.home() / ".consult-mcp" / "diffs"
        out_dir.mkdir(parents=True, exist_ok=True)
        timestamp = time.strftime("%Y%m%dT%H%M%S")
        out_path = out_dir / f"diff-{timestamp}.patch"
        # Avoid clobbering if multiple captures land in the same second.
        suffix = 0
        while out_path.exists():
            suffix += 1
            out_path = out_dir / f"diff-{timestamp}-{suffix}.patch"
        out_path.write_text(diff_text, encoding="utf-8")
        return str(out_path)

    # ---- mtime mode ----

    def _walk_files(self) -> list[Path]:
        """List all relevant files under base_path, excluding noise dirs/files."""
        out: list[Path] = []
        for p in self.base_path.rglob("*"):
            if not p.is_file():
                continue
            if any(part in EXCLUDED_DIRS for part in p.relative_to(self.base_path).parts):
                continue
            if p.suffix in EXCLUDED_FILE_SUFFIXES:
                continue
            if p.name in EXCLUDED_FILE_NAMES:
                continue
            out.append(p)
        return out

    def _snapshot(self) -> dict[str, tuple[int, int]]:
        snap: dict[str, tuple[int, int]] = {}
        for p in self._walk_files():
            try:
                st = p.stat()
            except OSError:
                continue
            rel = p.relative_to(self.base_path).as_posix()
            snap[rel] = (st.st_mtime_ns, st.st_size)
        return snap

    def _mtime_baseline(self) -> _MtimeBaseline:
        return _MtimeBaseline(files=self._snapshot())

    def _mtime_diff(self, baseline: _MtimeBaseline) -> dict:
        before = baseline.files
        after = self._snapshot()
        before_keys = set(before)
        after_keys = set(after)
        files_created = sorted(after_keys - before_keys)
        files_deleted = sorted(before_keys - after_keys)
        files_modified = sorted(
            k for k in (before_keys & after_keys) if before[k] != after[k]
        )
        return {
            "mode": "mtime",
            "files_modified": files_modified,
            "files_created": files_created,
            "files_deleted": files_deleted,
        }
