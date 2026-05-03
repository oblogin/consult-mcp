"""Boolean tree terminator + DONE-marker detector.

The terminator governs **soft** early-stop conditions inside a round-robin debate.
**Hard** terminations (max_turns ceiling, external cancel, all_slots_down, error) are
unconditional and not affected by the tree.

Tree leaves:
- ``max_turns`` — turns_completed >= max_turns
- ``done`` — last turn's response contains a standalone DONE marker (word-boundary)

Operators: ``and``, ``or``, ``not``.

Spec accepted by ``parse_terminator``:
- string presets: ``"any"`` (default = OR(max_turns, done)), ``"max_turns_only"``,
  ``"done_only"``
- JSON object: ``{"and": [...]}`` / ``{"or": [...]}`` / ``{"not": ...}`` with leaf names
  as nested strings.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

MAX_PARSE_DEPTH = 16


# ---------------------------------------------------------------------------
# DONE marker detection (B-02)
# ---------------------------------------------------------------------------

_DONE_RE = re.compile(r"(?<!\w)DONE(?!\w)", re.IGNORECASE)


def is_done_marker_present(text: str, scan_tail: int = 200) -> bool:
    """True iff a standalone ``DONE`` token appears in the last ``scan_tail`` chars.

    Word-boundary aware: ``"abandoned"``, ``"doneness"`` do NOT match. ``"I'm done."``
    does match (``.`` is not a word char). Case-insensitive.
    """
    if not isinstance(text, str) or not text:
        return False
    tail = text[-scan_tail:] if len(text) > scan_tail else text
    return _DONE_RE.search(tail) is not None


# ---------------------------------------------------------------------------
# Termination state + boolean tree (B-01)
# ---------------------------------------------------------------------------


@dataclass
class TerminationState:
    """State snapshot fed to ``Terminator.evaluate()`` between turns."""

    turns_completed: int
    max_turns: int
    last_response_done: bool


@dataclass
class Terminator:
    """Recursive boolean expression governing soft early-stop conditions."""

    op: str  # leaf_max_turns | leaf_done | and | or | not | always_false
    children: list[Terminator] = field(default_factory=list)

    def evaluate(self, state: TerminationState) -> bool:
        if self.op == "leaf_max_turns":
            return state.turns_completed >= state.max_turns
        if self.op == "leaf_done":
            return state.last_response_done
        if self.op == "always_false":
            return False
        if self.op == "and":
            return bool(self.children) and all(c.evaluate(state) for c in self.children)
        if self.op == "or":
            return any(c.evaluate(state) for c in self.children)
        if self.op == "not":
            return (
                bool(self.children)
                and not self.children[0].evaluate(state)
            )
        return False


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------

_LEAVES = {
    "max_turns": "leaf_max_turns",
    "done": "leaf_done",
}


def parse_terminator(spec: str | dict[str, Any]) -> Terminator:
    """Parse a preset string or JSON dict into a ``Terminator`` tree.

    Raises ``ValueError`` for unknown leaf names, malformed structure, or depth > 16.
    """
    if isinstance(spec, str):
        return _parse_preset(spec.strip())
    if isinstance(spec, dict):
        return _parse_node(spec, depth=0)
    raise ValueError(f"terminator spec must be str or dict, got {type(spec).__name__}")


def _parse_preset(name: str) -> Terminator:
    if not name or name == "any":
        # Default — OR(max_turns, done)
        return Terminator(
            op="or",
            children=[
                Terminator(op="leaf_max_turns"),
                Terminator(op="leaf_done"),
            ],
        )
    if name == "max_turns_only":
        return Terminator(op="leaf_max_turns")
    if name == "done_only":
        return Terminator(op="leaf_done")
    raise ValueError(
        f"Unknown terminator preset {name!r}; valid: any, max_turns_only, done_only"
    )


def _parse_node(spec: Any, depth: int) -> Terminator:
    if depth > MAX_PARSE_DEPTH:
        raise ValueError(f"terminator nested too deep (>{MAX_PARSE_DEPTH} levels)")
    if isinstance(spec, str):
        leaf_op = _LEAVES.get(spec)
        if leaf_op is None:
            raise ValueError(
                f"Unknown terminator leaf {spec!r}; valid: {sorted(_LEAVES)}"
            )
        return Terminator(op=leaf_op)
    if not isinstance(spec, dict) or len(spec) != 1:
        raise ValueError(
            "terminator object must have exactly one key from {'and', 'or', 'not'}"
        )
    op_key, payload = next(iter(spec.items()))
    if op_key in ("and", "or"):
        if not isinstance(payload, list) or not payload:
            raise ValueError(f"{op_key!r} must be a non-empty list")
        return Terminator(
            op=op_key,
            children=[_parse_node(c, depth + 1) for c in payload],
        )
    if op_key == "not":
        return Terminator(
            op="not",
            children=[_parse_node(payload, depth + 1)],
        )
    raise ValueError(
        f"Unknown terminator operator {op_key!r}; valid: and, or, not"
    )
