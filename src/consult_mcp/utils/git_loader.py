"""Async git diff loader (IT-004/B-01).

Used by ``diff_review`` to extract a unified diff from a git repository when the
caller passes ``git_ref`` instead of raw ``diff_text``. Self-contained — does not
depend on the ``DiffCapture`` class (which is implementation for ``implement``).
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path

log = logging.getLogger("consult_mcp.utils.git_loader")

DEFAULT_MAX_DIFF_BYTES = 200_000  # 200 KB


async def load_diff_from_git(
    ref: str,
    cwd: str,
    max_size: int = DEFAULT_MAX_DIFF_BYTES,
) -> str:
    """Run ``git diff <ref>`` in ``cwd`` and return the diff text.

    ``ref`` may be:
      - a range (``HEAD~3..HEAD``)
      - a commit sha or branch name (``git diff <ref>`` shows working-tree vs ref)
      - flags like ``--cached`` / ``--staged`` for staged changes

    Raises:
        RuntimeError: cwd doesn't exist, git missing, ``git diff`` non-zero exit.
    """
    cwd_path = Path(cwd).resolve()
    if not cwd_path.exists():
        raise RuntimeError(f"cwd does not exist: {cwd}")
    if not cwd_path.is_dir():
        raise RuntimeError(f"cwd is not a directory: {cwd}")

    log.debug("git diff: ref=%s cwd=%s", ref, cwd_path)
    try:
        proc = await asyncio.create_subprocess_exec(
            "git", "diff", ref,
            cwd=str(cwd_path),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except FileNotFoundError as exc:
        raise RuntimeError("git not found in PATH") from exc

    stdout_bytes, stderr_bytes = await proc.communicate()
    stderr = stderr_bytes.decode("utf-8", errors="replace")

    if proc.returncode != 0:
        # Detect "not a git repository" specifically for a friendlier error.
        if "not a git repository" in stderr.lower():
            raise RuntimeError(f"not a git repository: {cwd_path}")
        raise RuntimeError(f"git diff failed (rc={proc.returncode}): {stderr.strip()[:200]}")

    diff_text = stdout_bytes.decode("utf-8", errors="replace")

    if len(diff_text.encode("utf-8")) > max_size:
        truncated = diff_text.encode("utf-8")[:max_size].decode("utf-8", errors="replace")
        suffix = f"\n[... truncated, full diff was {len(diff_text.encode('utf-8'))} bytes ...]"
        return truncated + suffix

    return diff_text
