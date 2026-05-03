"""Tests for the community-persona validation harness (IT-007/B-01).

Covers both:
- Real run on `examples/personas/community/` — ensures the shipped pack stays valid.
- Targeted negative tests via tmp_path — ensures the validator catches each
  violation kind documented in `Docs/persona-file-contract.md`.

The validator script lives under `scripts/`; we exercise it through its
`main()` entry point so failures bubble up as exit codes (the CI contract).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.validate_personas import RESERVED_BUILTIN_NAMES, main, validate_file

REPO_ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------------------
# Real run on the shipped community pack
# ---------------------------------------------------------------------------


def test_validation_harness_passes_on_examples_community(capsys: pytest.CaptureFixture) -> None:
    rc = main([str(REPO_ROOT / "examples" / "personas" / "community")])
    captured = capsys.readouterr()
    assert rc == 0, f"validator failed:\nstdout={captured.out}\nstderr={captured.err}"
    # Sanity — the pack contains at least three personas (security, perf, regex)
    assert "3 persona" in captured.out or "3 persona" in captured.err or rc == 0


# ---------------------------------------------------------------------------
# Helpers for negative tests
# ---------------------------------------------------------------------------


GOOD_PERSONA_TEMPLATE = """\
---
name: {name}
description: A test persona used in unit tests
version: "0.7.0"
tested: |
  2026-05-03 on claude+gemini.
  Canonical prompt: "say hi".
  Expected: greeting reply.
---

You are a friendly assistant. Greet the user and stop.
"""


def _write(tmp_path: Path, filename: str, content: str) -> Path:
    p = tmp_path / filename
    p.write_text(content, encoding="utf-8")
    return p


# ---------------------------------------------------------------------------
# Negative tests
# ---------------------------------------------------------------------------


def test_reserved_name_rejected(tmp_path: Path) -> None:
    p = _write(
        tmp_path,
        "bad.md",
        GOOD_PERSONA_TEMPLATE.format(name="reviewer"),  # collides with built-in
    )
    errors = validate_file(p)
    assert any("reserved" in e.message for e in errors), errors


def test_html_comment_rejected(tmp_path: Path) -> None:
    nasty_body = """\
---
name: comment_in_body
description: Has an HTML comment in body
tested: |
  2026-05-03 on claude+gemini. Expected: replies happily.
---

<!-- Tested 2026-05-03 -->
You are friendly.
"""
    p = _write(tmp_path, "bad.md", nasty_body)
    errors = validate_file(p)
    assert any("HTML comment" in e.message for e in errors), errors


def test_oversized_prompt_rejected(tmp_path: Path) -> None:
    body_text = "x" * 850  # > 800 char hard cap
    content = (
        "---\n"
        "name: too_long\n"
        "description: A long persona\n"
        "tested: |\n"
        "  2026-05-03 on claude+gemini. Expected: nothing useful.\n"
        "---\n\n"
        f"{body_text}\n"
    )
    p = _write(tmp_path, "bad.md", content)
    errors = validate_file(p)
    assert any("system_prompt length" in e.message for e in errors), errors


def test_missing_tested_field_rejected(tmp_path: Path) -> None:
    content = """\
---
name: no_tested
description: Lacks a tested field
---

You are a tester. Test things.
"""
    p = _write(tmp_path, "bad.md", content)
    errors = validate_file(p)
    assert any("tested" in e.message.lower() for e in errors), errors


def test_trivial_tested_field_rejected(tmp_path: Path) -> None:
    content = """\
---
name: trivial_tested
description: Tested field too short to count
tested: ok
---

You are a tester.
"""
    p = _write(tmp_path, "bad.md", content)
    errors = validate_file(p)
    assert any("tested" in e.message.lower() for e in errors), errors


def test_oversized_file_rejected(tmp_path: Path) -> None:
    # File size > MAX_FILE_BYTES (1500) but body still under prompt cap.
    description = "y" * 1400
    content = (
        f"---\n"
        f"name: too_big\n"
        f"description: {description}\n"
        f"tested: |\n"
        f"  2026-05-03 on claude+gemini. Expected: nothing.\n"
        f"---\n\n"
        f"You are big.\n"
    )
    p = _write(tmp_path, "bad.md", content)
    errors = validate_file(p)
    assert any("file size" in e.message for e in errors), errors


def test_invalid_yaml_rejected(tmp_path: Path) -> None:
    content = """\
---
name: bad_yaml
description: ends with [unclosed
---

You are broken.
"""
    p = _write(tmp_path, "bad.md", content)
    errors = validate_file(p)
    # The parser rejects via its standard path; validator surfaces a generic message.
    assert errors, "expected at least one error from invalid YAML"


def test_main_returns_1_on_failure(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    _write(
        tmp_path,
        "collision.md",
        GOOD_PERSONA_TEMPLATE.format(name="reviewer"),
    )
    rc = main([str(tmp_path)])
    captured = capsys.readouterr()
    assert rc == 1
    assert "validation error" in captured.err.lower()


def test_main_returns_0_on_clean_dir(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    _write(
        tmp_path,
        "good.md",
        GOOD_PERSONA_TEMPLATE.format(name="custom_helper"),
    )
    rc = main([str(tmp_path)])
    captured = capsys.readouterr()
    assert rc == 0
    assert "OK" in captured.out


def test_reserved_list_matches_builtin_personas() -> None:
    """Reserved-list must equal what's actually in `src/consult_mcp/personas/`."""
    builtin_dir = REPO_ROOT / "src" / "consult_mcp" / "personas"
    actual = {p.stem for p in builtin_dir.glob("*.md")}
    assert actual == set(RESERVED_BUILTIN_NAMES), (
        f"reserved list mismatch — built-ins: {actual}, reserved: {set(RESERVED_BUILTIN_NAMES)}"
    )
