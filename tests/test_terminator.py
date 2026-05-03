"""Unit tests for terminator tree + DONE detector (IT-003/B-01 + B-02)."""

from __future__ import annotations

import pytest

from consult_mcp.debate.terminator import (
    TerminationState,
    Terminator,
    is_done_marker_present,
    parse_terminator,
)


def _state(turns: int, max_turns: int, done: bool) -> TerminationState:
    return TerminationState(turns_completed=turns, max_turns=max_turns, last_response_done=done)


# ---- DONE detector ----

def test_done_simple() -> None:
    assert is_done_marker_present("That's it. DONE")


def test_done_lowercase_case_insensitive() -> None:
    assert is_done_marker_present("done")


def test_done_with_punctuation_after() -> None:
    assert is_done_marker_present("I'm done.")


def test_done_inside_word_does_not_match() -> None:
    assert not is_done_marker_present("doneness")
    assert not is_done_marker_present("abandoned")


def test_done_outside_scan_tail_does_not_match() -> None:
    """If DONE is far from the end and scan_tail is small, it's not detected."""
    text = "DONE " + "x" * 500
    assert not is_done_marker_present(text, scan_tail=200)


def test_done_within_scan_tail_matches() -> None:
    text = "x" * 500 + " DONE"
    assert is_done_marker_present(text, scan_tail=20)


def test_done_empty_or_none_returns_false() -> None:
    assert not is_done_marker_present("")
    assert not is_done_marker_present(None)  # type: ignore[arg-type]


def test_done_matches_with_punct_before() -> None:
    """Period or quote before DONE still satisfies word-boundary."""
    assert is_done_marker_present("Conclusion: DONE")
    assert is_done_marker_present('"DONE"')


# ---- Terminator presets ----

def test_preset_any_or_max_turns_done() -> None:
    t = parse_terminator("any")
    # Either condition triggers.
    assert t.evaluate(_state(turns=5, max_turns=5, done=False)) is True
    assert t.evaluate(_state(turns=2, max_turns=5, done=True)) is True
    assert t.evaluate(_state(turns=2, max_turns=5, done=False)) is False


def test_preset_empty_string_is_any() -> None:
    """Empty/whitespace spec defaults to 'any'."""
    t = parse_terminator("")
    assert t.evaluate(_state(2, 5, True)) is True
    assert t.evaluate(_state(2, 5, False)) is False


def test_preset_max_turns_only() -> None:
    t = parse_terminator("max_turns_only")
    assert t.evaluate(_state(5, 5, True)) is True   # max hit
    assert t.evaluate(_state(2, 5, True)) is False  # DONE ignored


def test_preset_done_only() -> None:
    t = parse_terminator("done_only")
    assert t.evaluate(_state(99, 5, False)) is False  # max_turns ignored
    assert t.evaluate(_state(0, 5, True)) is True


def test_unknown_preset_raises() -> None:
    with pytest.raises(ValueError, match="Unknown terminator preset"):
        parse_terminator("unknown_preset")


# ---- Terminator JSON dict parsing ----

def test_dict_and() -> None:
    t = parse_terminator({"and": ["max_turns", "done"]})
    assert t.evaluate(_state(5, 5, True)) is True   # both
    assert t.evaluate(_state(5, 5, False)) is False
    assert t.evaluate(_state(2, 5, True)) is False


def test_dict_or() -> None:
    t = parse_terminator({"or": ["max_turns", "done"]})
    assert t.evaluate(_state(5, 5, False)) is True
    assert t.evaluate(_state(2, 5, True)) is True
    assert t.evaluate(_state(2, 5, False)) is False


def test_dict_not() -> None:
    """NOT(done) = stop only when DONE NOT seen → reverses leaf."""
    t = parse_terminator({"not": "done"})
    assert t.evaluate(_state(2, 5, False)) is True
    assert t.evaluate(_state(2, 5, True)) is False


def test_dict_nested() -> None:
    """OR(AND(max_turns, NOT(done)), done) — stop on done OR (max AND not yet done)."""
    spec = {"or": [{"and": ["max_turns", {"not": "done"}]}, "done"]}
    t = parse_terminator(spec)
    assert t.evaluate(_state(5, 5, False)) is True   # max + not done
    assert t.evaluate(_state(2, 5, True)) is True    # done
    assert t.evaluate(_state(2, 5, False)) is False


def test_dict_unknown_leaf() -> None:
    with pytest.raises(ValueError, match="Unknown terminator leaf"):
        parse_terminator({"and": ["unknown"]})


def test_dict_empty_and_array() -> None:
    with pytest.raises(ValueError, match="non-empty list"):
        parse_terminator({"and": []})


def test_dict_unknown_op() -> None:
    with pytest.raises(ValueError, match="Unknown terminator operator"):
        parse_terminator({"xor": ["max_turns"]})


def test_dict_too_many_keys() -> None:
    with pytest.raises(ValueError, match="exactly one key"):
        parse_terminator({"and": ["max_turns"], "or": ["done"]})


def test_depth_limit() -> None:
    """20 nested 'not' should exceed depth limit (16)."""
    spec: dict = "done"  # leaf
    for _ in range(20):
        spec = {"not": spec}
    with pytest.raises(ValueError, match="too deep"):
        parse_terminator(spec)


def test_invalid_type_raises() -> None:
    with pytest.raises(ValueError, match="must be str or dict"):
        parse_terminator(42)  # type: ignore[arg-type]


# ---- Terminator construction smoke ----

def test_always_false_evaluates_false() -> None:
    """Internal sentinel — never used by parser, but evaluator handles it."""
    assert Terminator(op="always_false").evaluate(_state(5, 5, True)) is False
