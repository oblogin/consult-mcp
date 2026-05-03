"""Async debate infrastructure: state machine, terminator, round-robin loop, archive."""

from consult_mcp.debate.loop import build_turn_prompt, run_debate_loop
from consult_mcp.debate.state import (
    CancellationRegistry,
    DebateState,
    DebateStore,
    DebateTurn,
    new_debate_id,
)
from consult_mcp.debate.terminator import (
    TerminationState,
    Terminator,
    is_done_marker_present,
    parse_terminator,
)

__all__ = [
    "CancellationRegistry",
    "DebateState",
    "DebateStore",
    "DebateTurn",
    "TerminationState",
    "Terminator",
    "build_turn_prompt",
    "is_done_marker_present",
    "new_debate_id",
    "parse_terminator",
    "run_debate_loop",
]
