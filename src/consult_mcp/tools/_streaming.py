"""FastMCP Context bridge — safe `report_progress` + `info` wrappers (IT-008/A-02).

`mcp.server.fastmcp.Context.report_progress` semantics (verified in
`Docs/fastmcp-streaming-contract.md`):

- If the client did not pass `_meta.progressToken` → silent no-op.
- If the client disconnected mid-tool → underlying `send_notification` raises
  `anyio.BrokenResourceError` / `ClosedResourceError`.

This module hides both behind one helper. After the first failure we set a
"progress disabled" flag so we don't pay the exception cost on every turn — the
client is gone, future emits would also fail, just stop trying.
"""

from __future__ import annotations

import logging
from typing import Any

log = logging.getLogger("consult_mcp.tools._streaming")


class ProgressBridge:
    """One-shot wrapper around a FastMCP `Context` for a single tool invocation.

    Lifetime is tied to the tool call. After the first failed emit the bridge
    becomes inert (`_disabled = True`); further calls are no-ops.

    Use ``as_callback()`` to get a coroutine matching ``loop.ProgressCallback``.
    """

    def __init__(self, ctx: Any | None) -> None:
        self._ctx = ctx
        self._disabled = ctx is None

    @property
    def disabled(self) -> bool:
        return self._disabled

    async def report(
        self,
        progress: int | float,
        total: int | float | None,
        message: str,
    ) -> None:
        """Emit a progress notification + info message. Never raises."""
        if self._disabled:
            return
        try:
            await self._ctx.report_progress(progress=progress, total=total, message=message)
        except Exception as exc:  # noqa: BLE001 — write to closed stream / SDK bug / etc
            log.warning(
                "progress emit failed (%s); disabling for the rest of this call", exc,
            )
            self._disabled = True
            return

        # `ctx.info` writes to the same stream — if `report_progress` succeeded,
        # info usually does too, but we still wrap defensively.
        try:
            await self._ctx.info(message)
        except Exception as exc:  # noqa: BLE001
            log.debug("ctx.info failed (%s); continuing", exc)

    async def __call__(self, progress: int, total: int, message: str) -> None:
        """Allow direct use as ``loop.ProgressCallback``."""
        await self.report(progress, total, message)

    def as_callback(self):
        """Return an async-callable matching ``loop.ProgressCallback``."""
        return self


__all__ = ["ProgressBridge"]
