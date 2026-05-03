"""Round-robin debate loop + history truncation (C-01, C-02).

The loop runs as a single asyncio task spawned by ``debate_start``. It mutates
``DebateState`` in place: appends turns, updates ``rotation_cursor``, marks failed
slots ``slot_down``, and finally sets ``state``/``terminated_by``/``finished_at`` on
exit. ``DebateStore`` keeps the same instance so external callers see progress live.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone

from consult_mcp import server as _server
from consult_mcp.agents.base import CLIAgentError
from consult_mcp.debate.state import CancellationRegistry, DebateState, DebateTurn
from consult_mcp.debate.terminator import (
    TerminationState,
    is_done_marker_present,
    parse_terminator,
)

# Async callback signature: (turns_done, max_turns, message) -> awaitable.
# Invoked after each turn finishes (success or failure). Misbehaving callbacks
# are sandboxed by the loop so they cannot crash the debate.
ProgressCallback = Callable[[int, int, str], Awaitable[None]]

# Slot-down policy: only TIMEOUT is treated as transient (network hiccups, model
# overload). Everything else — missing CLI, spawn failure, definitive cli_error,
# undefined state — is permanent for the duration of this debate.
_TRANSIENT_ERROR_KINDS = frozenset({CLIAgentError.KIND_TIMEOUT})

log = logging.getLogger("consult_mcp.debate.loop")

# Imported lazily by tests via patching; archive_save is called only on terminal exit.
try:  # pragma: no cover — imported here so the loop can call it; absent tests OK
    from consult_mcp.debate.archive import archive_save
except ImportError:  # archive module not yet built (E-01/E-02)
    async def archive_save(state: DebateState) -> None:  # type: ignore[override]
        log.debug("archive_save stub (archive module not yet imported): %s", state.id)


HISTORY_OMITTED_MARKER = "*[... {n} earlier turn{s} omitted ...]*"


def build_turn_prompt(state: DebateState, speaker_idx: int, turn_idx: int) -> str:
    """Build the prompt fed to the speaker on this turn.

    Includes the topic, prior conversation (truncated to fit history_window), and a
    "your turn" cue with the DONE-marker instruction.
    """
    parts: list[str] = [f"## Topic\n{state.topic}\n\n"]

    if state.transcript:
        parts.append("## Conversation so far\n")
        N = len(state.transcript)
        W = state.history_window
        if N <= W:
            shown = state.transcript
            omitted_count = 0
        elif W <= 1:
            # Window of 1 means: show only the very first turn as anchor.
            # Without this guard, transcript[-(W-1):] = transcript[-0:] = full list.
            shown = [state.transcript[0]]
            omitted_count = N - 1
        else:
            shown = [state.transcript[0]] + state.transcript[-(W - 1):]
            omitted_count = N - W

        for i, turn in enumerate(shown):
            response = turn.response if turn.response else "(no response)"
            parts.append(
                f"\n### Turn {turn.index + 1} — {turn.role}\n{response}\n"
            )
            if omitted_count > 0 and i == 0:
                parts.append(
                    "\n"
                    + HISTORY_OMITTED_MARKER.format(
                        n=omitted_count, s="" if omitted_count == 1 else "s",
                    )
                    + "\n"
                )
        parts.append("\n")

    parts.append(
        f"## Your turn (Turn {turn_idx + 1} of up to {state.max_turns}, "
        f"role={state.agents[speaker_idx]})\n"
        "Contribute your perspective. Stay focused on the topic. If you believe "
        "the discussion has converged and no further turns are needed, end your "
        "message with the literal token DONE."
    )
    return "".join(parts)


def _pick_next_speaker(state: DebateState) -> int | None:
    """Walk rotation cursor to the next non-down slot. Returns idx or None if all down."""
    n = len(state.agents)
    for probe in range(n):
        candidate = (state.rotation_cursor + probe) % n
        if not state.slot_down[candidate]:
            return candidate
    return None


async def run_debate_loop(
    state: DebateState,
    progress_callback: ProgressCallback | None = None,
) -> None:
    """Run the round-robin loop until terminated. Mutates ``state`` in place.

    This coroutine is spawned via ``asyncio.create_task`` from ``debate_start`` and
    its handle stored in ``state.task_handle``. External cancel uses the per-id
    counter from ``CancellationRegistry``; ``asyncio.CancelledError`` is also handled
    cleanly.

    ``progress_callback`` (if provided) is awaited after each turn with
    ``(turns_done, max_turns, message)``. Backward-compat default: ``None`` ⇒ no
    progress wiring (matches v0.4 ``debate_start`` behaviour). Callback exceptions
    are caught and logged — they never crash the debate.
    """
    state.state = "running"
    state.terminator = parse_terminator(state.terminator_spec)
    cancel_reg = CancellationRegistry.get()
    snapshot = state.cancel_generation_at_start

    if _server._AGENTS is None:
        log.error("debate %s: cannot start — agent registry not initialized", state.id)
        state.state = "error"
        state.terminated_by = "all_slots_down"
        state.error_message = "Agent registry not initialized"
        state.finished_at = datetime.now(timezone.utc)
        try:
            await archive_save(state)
        except Exception:  # noqa: BLE001
            log.exception("debate %s: archive_save failed", state.id)
        return

    try:
        terminated_naturally = False
        for turn_idx in range(state.max_turns):
            if cancel_reg.is_cancelled_since(state.id, snapshot):
                state.terminated_by = "cancel"
                terminated_naturally = True
                break

            speaker_idx = _pick_next_speaker(state)
            if speaker_idx is None:
                state.terminated_by = "all_slots_down"
                terminated_naturally = True
                break
            state.rotation_cursor = (speaker_idx + 1) % len(state.agents)

            prompt = build_turn_prompt(state, speaker_idx, turn_idx)
            speaker_name = state.agents[speaker_idx]
            persona_obj = _resolve_persona(state.persona)

            try:
                out = await _server._AGENTS.get(speaker_name).run(
                    prompt=prompt,
                    system_prompt=persona_obj.system_prompt if persona_obj else None,
                    timeout=state.timeout_seconds_per_turn,
                )
                turn = DebateTurn(
                    index=turn_idx, role=speaker_name, speaker_idx=speaker_idx,
                    response=out.content, duration_seconds=out.duration_seconds,
                    succeeded=True,
                )
            except CLIAgentError as exc:
                turn = DebateTurn(
                    index=turn_idx, role=speaker_name, speaker_idx=speaker_idx,
                    response="", duration_seconds=0.0, succeeded=False, error=str(exc),
                )
                # Mark down on every non-transient error — missing CLI / spawn failure /
                # definitive cli_error / undefined state. Only TIMEOUT is retried.
                # Older code keyed on returncode, but spawn_failed/not_found also have
                # returncode=None and would (incorrectly) keep retrying forever.
                if exc.kind not in _TRANSIENT_ERROR_KINDS:
                    state.slot_down[speaker_idx] = True

            state.transcript.append(turn)
            log.info(
                "debate %s: turn %d/%d speaker=%s succeeded=%s duration=%.2fs",
                state.id, turn_idx + 1, state.max_turns, speaker_name,
                turn.succeeded, turn.duration_seconds,
            )

            # Cancel-after-completed-turn check (between this turn finishing and next start).
            # Done BEFORE progress emit so a cancelled debate doesn't push noise to the client.
            if cancel_reg.is_cancelled_since(state.id, snapshot):
                state.terminated_by = "cancel"
                terminated_naturally = True
                break

            # Emit progress after every turn (success or failure). Sandboxed: a
            # broken callback (client disconnect, bug) never crashes the debate.
            if progress_callback is not None:
                try:
                    await progress_callback(
                        turn_idx + 1,
                        state.max_turns,
                        f"Turn {turn_idx + 1}/{state.max_turns} — {speaker_name}"
                        + (" finished" if turn.succeeded else " failed"),
                    )
                except Exception:  # noqa: BLE001 — callback is untrusted
                    log.exception(
                        "debate %s: progress_callback raised; suppressing", state.id,
                    )

            if not turn.succeeded:
                continue

            term_state = TerminationState(
                turns_completed=len(state.transcript),
                max_turns=state.max_turns,
                last_response_done=is_done_marker_present(turn.response),
            )
            if state.terminator.evaluate(term_state):
                state.terminated_by = (
                    "done" if term_state.last_response_done else "max_turns"
                )
                terminated_naturally = True
                break

        if not terminated_naturally:
            # for-loop exhausted normally — every slot of max_turns ran.
            state.terminated_by = "max_turns"

        # Final state classification.
        if state.terminated_by == "cancel":
            state.state = "cancelled"
        elif state.terminated_by == "all_slots_down":
            state.state = "error"
        elif not state.transcript:
            # No turns happened at all (e.g. max_turns=0 if a future caller bypasses
            # debate_start's >=2 check, or the loop bailed before the first turn).
            # state="completed" with an empty transcript would lie.
            state.state = "error"
            if not state.error_message:
                state.error_message = "Debate ended with no turns recorded"
        elif not any(t.succeeded for t in state.transcript):
            # Every turn failed (e.g. all transient timeouts that didn't slot anyone
            # down). Reporting state="completed" with zero successful turns would
            # silently lie to the caller — reclassify as error.
            state.state = "error"
            if not state.error_message:
                state.error_message = (
                    f"All {len(state.transcript)} turns failed (no successful response)"
                )
        else:
            state.state = "completed"

    except asyncio.CancelledError:
        state.state = "cancelled"
        state.terminated_by = "cancel"
        raise
    except Exception as exc:  # noqa: BLE001 — last-resort: log + record + continue
        log.exception("debate %s: loop crashed", state.id)
        state.state = "error"
        state.error_message = str(exc)
    finally:
        state.finished_at = datetime.now(timezone.utc)
        try:
            await archive_save(state)
        except Exception:  # noqa: BLE001 — archiving is best-effort
            log.exception("debate %s: archive_save failed", state.id)


def _resolve_persona(name: str):
    """Look up persona; fall back to default if name is unknown."""
    personas = _server._PERSONAS
    if personas is None:
        return None
    try:
        return personas.get(name)
    except KeyError:
        log.warning("debate: unknown persona %r, using 'default'", name)
        try:
            return personas.get("default")
        except KeyError:
            return None
