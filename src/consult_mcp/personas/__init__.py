"""Persona registry — loads markdown system prompts with YAML frontmatter.

Persona file format::

    ---
    name: architect
    description: Software architect — focuses on design and trade-offs
    ---

    You are a senior software architect. Your task is to:
    1. ...

The body after the second ``---`` becomes the system prompt, used verbatim.

Sources at load time, in priority order (later wins):
1. Built-in: ``importlib.resources.files("consult_mcp") / "personas" / "*.md"``
2. User overrides: ``~/.consult-mcp/personas/*.md``

If the built-in caller has zero valid personas at load time, ``RuntimeError`` is raised
— that's a packaging invariant, not a runtime condition.
"""

from __future__ import annotations

import importlib.resources
import logging
from dataclasses import dataclass
from pathlib import Path

import yaml

log = logging.getLogger("consult_mcp.personas")


@dataclass(frozen=True)
class Persona:
    name: str
    description: str
    system_prompt: str


def _split_frontmatter(text: str) -> tuple[str, str] | None:
    """Split a markdown file with YAML frontmatter into (frontmatter_yaml, body).

    Returns None if the file does not start with a ``---`` fence.
    """
    if not text.startswith("---"):
        return None
    # Strip the opening fence + newline.
    after_open = text[3:].lstrip("\r")
    if after_open.startswith("\n"):
        after_open = after_open[1:]
    end = after_open.find("\n---")
    if end == -1:
        return None
    frontmatter = after_open[:end]
    body = after_open[end + 4 :]  # skip "\n---"
    if body.startswith("\r"):
        body = body[1:]
    if body.startswith("\n"):
        body = body[1:]
    return frontmatter, body


def _parse_persona_file(path_label: str, text: str) -> Persona | None:
    """Parse one persona markdown file. Returns Persona or None (with warning logged)."""
    split = _split_frontmatter(text)
    if split is None:
        log.warning("Skipping %s: missing or unterminated YAML frontmatter", path_label)
        return None
    frontmatter_yaml, body = split
    try:
        meta = yaml.safe_load(frontmatter_yaml) or {}
    except yaml.YAMLError as exc:
        log.warning("Skipping %s: invalid YAML frontmatter: %s", path_label, exc)
        return None
    if not isinstance(meta, dict):
        log.warning("Skipping %s: frontmatter must be a YAML mapping", path_label)
        return None
    name = meta.get("name")
    description = meta.get("description")
    if not isinstance(name, str) or not name.strip():
        log.warning("Skipping %s: missing or non-string 'name' field", path_label)
        return None
    if not isinstance(description, str) or not description.strip():
        log.warning("Skipping %s: missing or non-string 'description' field", path_label)
        return None
    system_prompt = body.strip()
    if not system_prompt:
        log.warning("Skipping %s: persona body (system prompt) is empty", path_label)
        return None
    return Persona(name=name.strip(), description=description.strip(), system_prompt=system_prompt)


def _builtin_persona_files() -> list[tuple[str, str]]:
    """Return list of (label, content) tuples for all built-in persona markdown files."""
    out: list[tuple[str, str]] = []
    personas_dir = importlib.resources.files("consult_mcp") / "personas"
    try:
        entries = list(personas_dir.iterdir())
    except (FileNotFoundError, NotADirectoryError):
        return out
    for entry in entries:
        if not entry.name.endswith(".md"):
            continue
        try:
            text = entry.read_text(encoding="utf-8")
        except OSError as exc:
            log.warning("Skipping built-in persona %s: %s", entry.name, exc)
            continue
        out.append((f"builtin:{entry.name}", text))
    return out


def _user_persona_files() -> list[tuple[str, str]]:
    """Return list of (label, content) tuples for user override personas."""
    out: list[tuple[str, str]] = []
    user_dir = Path.home() / ".consult-mcp" / "personas"
    if not user_dir.is_dir():
        return out
    for entry in sorted(user_dir.iterdir()):
        if not entry.is_file() or entry.suffix != ".md":
            continue
        try:
            text = entry.read_text(encoding="utf-8")
        except OSError as exc:
            log.warning("Skipping user persona %s: %s", entry, exc)
            continue
        out.append((f"user:{entry.name}", text))
    return out


class PersonaRegistry:
    """Singleton registry of available personas (built-in + user overrides)."""

    _instance: PersonaRegistry | None = None

    def __init__(self, personas: dict[str, Persona]) -> None:
        self._personas = personas

    @classmethod
    def load(cls, *, force: bool = False) -> PersonaRegistry:
        """Return the singleton registry. ``force=True`` re-scans disk."""
        if cls._instance is None or force:
            cls._instance = cls._build()
        return cls._instance

    @classmethod
    def _build(cls) -> PersonaRegistry:
        personas: dict[str, Persona] = {}
        builtins_loaded = 0
        # Built-ins first, user overrides last so they win on name collision.
        for label, text in _builtin_persona_files():
            persona = _parse_persona_file(label, text)
            if persona is None:
                continue
            personas[persona.name] = persona
            builtins_loaded += 1

        if builtins_loaded == 0:
            raise RuntimeError(
                "PersonaRegistry: no valid built-in personas found. "
                "Packaging is broken — src/consult_mcp/personas/ should contain at least one valid .md file."
            )

        for label, text in _user_persona_files():
            persona = _parse_persona_file(label, text)
            if persona is None:
                continue
            if persona.name in personas:
                log.info("User persona %r overrides built-in", persona.name)
            personas[persona.name] = persona

        log.info("PersonaRegistry loaded %d personas: %s", len(personas), sorted(personas))
        return cls(personas)

    def reload(self) -> None:
        """Re-scan disk and replace the in-memory map atomically."""
        rebuilt = type(self)._build()
        self._personas = rebuilt._personas

    def get(self, name: str) -> Persona:
        """Look up a persona by name. Raises KeyError if unknown."""
        try:
            return self._personas[name]
        except KeyError:
            raise KeyError(
                f"No persona registered as {name!r}. Available: {sorted(self._personas)}"
            ) from None

    def names(self) -> list[str]:
        """Return all registered persona names, sorted."""
        return sorted(self._personas)

    def descriptions(self) -> dict[str, str]:
        """Return mapping ``name → description`` for use in tool docstrings/schemas."""
        return {n: self._personas[n].description for n in sorted(self._personas)}


__all__ = ["Persona", "PersonaRegistry"]
