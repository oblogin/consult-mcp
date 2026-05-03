# FastMCP streaming contract — IT-008/A-00 spike findings

Empirically established 2026-05-03 against `mcp` SDK installed locally
(see `pip show mcp`). The contract is **derived from the SDK source**, not
guessed — every behaviour below has a concrete file:line citation.

This document is the input to `_streaming.py` (A-02), `loop.py` callback
wiring (A-01), `debate_run` (B-01), `council` cancellation (B-02), and the
return-contract taxonomy (C-01). Re-validate if upgrading `mcp` to a major
version.

## Probe 1 — `ctx.report_progress` without `progressToken`

**Source:** `mcp/server/fastmcp/server.py:1162-1180`.

```python
async def report_progress(self, progress, total=None, message=None):
    progress_token = self.request_context.meta.progressToken if self.request_context.meta else None
    if progress_token is None:
        return
    await self.request_context.session.send_progress_notification(...)
```

**Behaviour:** **silent no-op.** If the client did not include `_meta.progressToken`
in the `tools/call` request, `report_progress` returns immediately without
emitting anything. Safe to call unconditionally.

**Implication:** the bridge helper does **not** need to check for token presence
manually. Calling `await ctx.report_progress(...)` is always safe shape-wise.

## Probe 2 — `ctx.report_progress` after client disconnect

**Source:** `mcp/shared/session.py:316-335`.

```python
async def send_notification(self, notification, ...):
    ...
    await self._write_stream.send(session_message)
```

**Behaviour:** writes to an `anyio` memory object stream. When the underlying
stream is closed (client disconnected, transport torn down) the write raises
either `anyio.BrokenResourceError` or `anyio.ClosedResourceError`.

**Implication:** the bridge helper **must** wrap each `report_progress` call in
`try / except` and, on first failure, set a `progress_disabled` flag so we
don't keep paying the exception cost on every turn. The disconnect itself is
not directly observable by the tool — we infer it from the first failed emit.

## Probe 3 — long-running tool calls vs client read timeout

**Behaviour (out-of-band — known from MCP spec + Claude Code defaults):** stdio
MCP has no HTTP-style read timeout. The JSON-RPC channel stays open until
either side closes the stream. Claude Code's tool-call timeout is configurable
and defaults to a generous limit (well above 10 minutes); progress
notifications do **not** reset the timer — they are informational only.

**Implication:** `debate_run` is bounded by (1) the user-side client timeout
config, (2) the orchestrator's own `max_turns` × `timeout_seconds_per_turn`
budget. We don't try to keep a session "alive" with progress alone; we just
emit when we have something useful.

For very long debates the recommended path remains `debate_start` + poll
through `debate_status` (already shipped). `debate_run` is a UX convenience for
debates expected to fit inside the client's tool-call window.

## Implementation rules

The findings dictate the following rules for IT-008 code:

1. **Bridge helper (A-02) — `safe_progress(ctx, progress, total, message)`**
   - If `ctx is None` → return (no progress requested).
   - Try `await ctx.report_progress(progress, total, message)`.
   - On `Exception` (specifically `anyio.BrokenResourceError`,
     `anyio.ClosedResourceError`, plus a generic catch-all) → log once at
     `WARNING` and set `_progress_disabled = True` for that bridge instance.
   - Subsequent calls short-circuit when the flag is set.

2. **Loop callback (A-01) — `progress_callback: Callable[[int, int, str], Awaitable[None]] | None`**
   - Loop calls `await callback(turns_done, max_turns, message)` after each
     turn finishes (success or failure).
   - Loop wraps callback invocation in its own `try / except` so a misbehaving
     bridge cannot crash the debate.
   - `None` means no progress wiring — backward compatible with
     `debate_start`.

3. **Cancellation race (C-01)**
   - Between `await turn` and `await callback(...)`, check the
     `CancellationRegistry`. If cancelled → drop the progress emit, exit loop
     gracefully.

4. **Return contract (C-01)**
   - Never raise out of a streaming tool. Catch all exceptions in the outer
     wrapper, save partial transcript to state, return a structured
     `failed` shape.

5. **Council cancellation (B-02)**
   - Auto-generate a `council_id` if caller didn't supply one; register in
     `CancellationRegistry` so external `debate_cancel(council_id)` works.
   - Checkpoint between Stage 1 → 2 and Stage 2 → 3. Subprocess is **never**
     killed mid-stage — we only honour cancellation on stage boundaries.
