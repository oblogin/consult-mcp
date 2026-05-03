"""CI gate for community persona files (IT-007/B-01).

Walks one or more directories of `*.md` persona files and asserts each one
satisfies the contract documented in ``Docs/persona-file-contract.md``:

- Parses cleanly via ``consult_mcp.personas._parse_persona_file``
- ``name`` is NOT a reserved built-in name
- ``system_prompt`` length ≤ 800 chars
- Body contains no HTML comments (``<!--``)
- Frontmatter has a non-trivial ``tested:`` field (≥ 20 chars)
- File size < 1500 bytes

Usage::

    python -m scripts.validate_personas examples/personas/community

Exits 0 on success, 1 on any violation. Prints a summary line per file.

This script is invoked by ``tests/test_community_personas.py``; it can also be
run manually or wired into CI directly.
"""

from __future__ import annotations

import argparse
import logging
import sys
from dataclasses import dataclass
from pathlib import Path

import yaml

from consult_mcp.personas import _parse_persona_file, _split_frontmatter

RESERVED_BUILTIN_NAMES = frozenset({
    "default",
    "architect",
    "reviewer",
    "researcher",
    "researcher_current",
    "coder",
    "skeptic",
    "planner",
})

MAX_PROMPT_CHARS = 800
MAX_FILE_BYTES = 1500
MIN_TESTED_LEN = 20


@dataclass(frozen=True)
class ValidationError:
    path: Path
    message: str

    def __str__(self) -> str:
        return f"{self.path}: {self.message}"


def validate_file(path: Path) -> list[ValidationError]:
    """Validate one persona file. Returns empty list on success."""
    errors: list[ValidationError] = []
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return [ValidationError(path, f"read failed: {exc}")]

    # Use the actual on-disk size, not the post-decode length. read_text()
    # normalises CRLF→LF on Windows, which would silently undercount bytes.
    try:
        file_size = path.stat().st_size
    except OSError as exc:
        return [ValidationError(path, f"stat failed: {exc}")]
    if file_size > MAX_FILE_BYTES:
        errors.append(ValidationError(
            path, f"file size {file_size} bytes exceeds hard limit {MAX_FILE_BYTES}",
        ))

    persona = _parse_persona_file(path.name, text)
    if persona is None:
        return errors + [ValidationError(
            path, "parser rejected file (see preceding warning log)",
        )]

    # Compare case-insensitively so `Reviewer` / `REVIEWER` don't slip past
    # and then collide at runtime under case-insensitive registries.
    if persona.name.lower() in RESERVED_BUILTIN_NAMES:
        errors.append(ValidationError(
            path,
            f"name {persona.name!r} collides with reserved built-in; "
            f"reserved={sorted(RESERVED_BUILTIN_NAMES)}",
        ))

    if len(persona.system_prompt) > MAX_PROMPT_CHARS:
        errors.append(ValidationError(
            path,
            f"system_prompt length {len(persona.system_prompt)} exceeds {MAX_PROMPT_CHARS}",
        ))

    # Inspect raw body, not the stripped/parsed prompt — we want HTML comments
    # detected even if they sit at file edges where `.strip()` would NOT remove them.
    split = _split_frontmatter(text)
    if split is None:
        # Reaching here means the parser accepted the file (we already returned
        # otherwise) but our own split helper does not — a frontmatter parser
        # contract drift. Fail closed: the contract requires frontmatter, so
        # silently skipping the tested/HTML-comment checks is unsafe.
        errors.append(ValidationError(
            path, "frontmatter not detectable by the validator's split helper",
        ))
        return errors

    _, body = split
    if "<!--" in body:
        errors.append(ValidationError(
            path,
            "body contains HTML comment ('<!--'); test metadata belongs in "
            "the 'tested:' frontmatter field instead",
        ))

    # Re-parse frontmatter just to read the optional `tested` field — the
    # parser doesn't expose it via `Persona`.
    try:
        meta = yaml.safe_load(split[0]) or {}
    except yaml.YAMLError:
        meta = {}
    tested = meta.get("tested") if isinstance(meta, dict) else None
    if not isinstance(tested, str) or len(tested.strip()) < MIN_TESTED_LEN:
        errors.append(ValidationError(
            path,
            f"missing or trivial 'tested:' frontmatter (need ≥ {MIN_TESTED_LEN} chars; "
            "record date, agents tested, expected behaviour)",
        ))

    return errors


def validate_dir(directory: Path) -> tuple[int, list[ValidationError]]:
    """Validate every ``*.md`` in ``directory``. Returns (count, errors)."""
    if not directory.is_dir():
        return 0, [ValidationError(directory, "not a directory")]
    md_files = sorted(p for p in directory.glob("*.md") if p.name != "README.md")
    all_errors: list[ValidationError] = []
    for path in md_files:
        all_errors.extend(validate_file(path))
    return len(md_files), all_errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="validate_personas",
        description="Validate community persona files against the contract.",
    )
    parser.add_argument(
        "paths",
        nargs="+",
        type=Path,
        help="Directories containing *.md persona files",
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Show every file checked, not just failures",
    )
    args = parser.parse_args(argv)

    # Personas-loader emits warnings via `logging`; surface them so the user
    # sees the underlying reason for parser rejection.
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")

    total_files = 0
    total_errors: list[ValidationError] = []
    for directory in args.paths:
        count, errors = validate_dir(directory)
        total_files += count
        total_errors.extend(errors)
        if args.verbose:
            print(f"{directory}: {count} file(s) checked, {len(errors)} error(s)")

    if total_errors:
        print(f"\n{len(total_errors)} validation error(s):", file=sys.stderr)
        for err in total_errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(f"OK: {total_files} persona(s) validated, no errors.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
