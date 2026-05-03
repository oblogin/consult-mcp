"""Unit tests for PersonaRegistry and helpers (C-01).

Built-in markdown files arrive in C-02; here we test the loader logic in isolation
by monkeypatching ``_builtin_persona_files`` and using a tmp ``~/.consult-mcp/personas/``.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from consult_mcp.personas import (
    Persona,
    PersonaRegistry,
    _parse_persona_file,
    _split_frontmatter,
)

VALID_PERSONA = """---
name: tester
description: A test persona — exists for unit tests only
---

You are a test persona. Respond concisely.
"""


# ---- _split_frontmatter ----

def test_split_frontmatter_happy_path() -> None:
    result = _split_frontmatter("---\nname: x\n---\nbody text\n")
    assert result is not None
    fm, body = result
    assert "name: x" in fm
    assert body.strip() == "body text"


def test_split_frontmatter_missing_open_fence() -> None:
    assert _split_frontmatter("no fence at all\n") is None


def test_split_frontmatter_unterminated() -> None:
    """File starts with --- but never closes it."""
    assert _split_frontmatter("---\nname: x\nno close fence\n") is None


def test_split_frontmatter_with_crlf() -> None:
    """Windows line endings should still parse."""
    result = _split_frontmatter("---\r\nname: x\r\n---\r\nbody\r\n")
    assert result is not None
    fm, body = result
    assert "name: x" in fm
    assert "body" in body


# ---- _parse_persona_file ----

def test_parse_persona_file_valid() -> None:
    persona = _parse_persona_file("test.md", VALID_PERSONA)
    assert persona is not None
    assert persona.name == "tester"
    assert "test persona" in persona.description.lower()
    assert persona.system_prompt.startswith("You are")


def test_parse_persona_file_missing_frontmatter() -> None:
    assert _parse_persona_file("test.md", "no frontmatter\n\nbody\n") is None


def test_parse_persona_file_missing_name() -> None:
    text = "---\ndescription: no name\n---\n\nbody\n"
    assert _parse_persona_file("test.md", text) is None


def test_parse_persona_file_missing_description() -> None:
    text = "---\nname: x\n---\n\nbody\n"
    assert _parse_persona_file("test.md", text) is None


def test_parse_persona_file_empty_body() -> None:
    text = "---\nname: x\ndescription: y\n---\n\n   \n"
    assert _parse_persona_file("test.md", text) is None


def test_parse_persona_file_invalid_yaml() -> None:
    text = "---\nname: : invalid yaml :\n---\nbody"
    assert _parse_persona_file("test.md", text) is None


def test_parse_persona_file_handles_url_in_description() -> None:
    """Plain key:value parser would choke on URLs; pyyaml handles them."""
    text = (
        "---\n"
        "name: researcher\n"
        "description: Researcher with web search at https://example.com/docs\n"
        "---\n\n"
        "body content\n"
    )
    persona = _parse_persona_file("test.md", text)
    assert persona is not None
    assert "https://example.com/docs" in persona.description


# ---- PersonaRegistry (with mocked built-in source) ----

@pytest.fixture
def fake_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    fake = tmp_path / "home"
    fake.mkdir()
    monkeypatch.setattr(Path, "home", lambda: fake)
    return fake


@pytest.fixture
def mock_builtins(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str]]:
    """Replace _builtin_persona_files with a controllable list."""
    storage: list[tuple[str, str]] = []
    monkeypatch.setattr(
        "consult_mcp.personas._builtin_persona_files",
        lambda: list(storage),
    )
    # Reset singleton so each test gets a fresh load.
    monkeypatch.setattr(PersonaRegistry, "_instance", None)
    return storage


def test_registry_loads_builtins(mock_builtins: list[tuple[str, str]]) -> None:
    mock_builtins.append(("builtin:default.md", VALID_PERSONA))
    reg = PersonaRegistry.load(force=True)
    assert reg.names() == ["tester"]
    p = reg.get("tester")
    assert isinstance(p, Persona)


def test_registry_raises_when_no_valid_builtins(
    mock_builtins: list[tuple[str, str]],
) -> None:
    """Empty built-in list = packaging invariant violation = RuntimeError."""
    with pytest.raises(RuntimeError, match="no valid built-in personas"):
        PersonaRegistry.load(force=True)


def test_registry_skips_invalid_builtin_but_loads_others(
    mock_builtins: list[tuple[str, str]],
) -> None:
    mock_builtins.append(("builtin:broken.md", "no frontmatter here"))
    mock_builtins.append(("builtin:good.md", VALID_PERSONA))
    reg = PersonaRegistry.load(force=True)
    assert reg.names() == ["tester"]


def test_registry_user_override_wins(
    mock_builtins: list[tuple[str, str]],
    fake_home: Path,
) -> None:
    """User persona with same name as built-in replaces it."""
    mock_builtins.append(("builtin:tester.md", VALID_PERSONA))
    user_dir = fake_home / ".consult-mcp" / "personas"
    user_dir.mkdir(parents=True)
    overridden = """---
name: tester
description: User-overridden tester
---

Custom prompt body.
"""
    (user_dir / "tester.md").write_text(overridden, encoding="utf-8")
    reg = PersonaRegistry.load(force=True)
    p = reg.get("tester")
    assert "User-overridden" in p.description
    assert "Custom prompt" in p.system_prompt


def test_registry_user_adds_new_persona(
    mock_builtins: list[tuple[str, str]],
    fake_home: Path,
) -> None:
    """User can add a new persona name not present in built-ins."""
    mock_builtins.append(("builtin:default.md", VALID_PERSONA))
    user_dir = fake_home / ".consult-mcp" / "personas"
    user_dir.mkdir(parents=True)
    extra = """---
name: my_role
description: Custom user role
---

Custom system prompt.
"""
    (user_dir / "my_role.md").write_text(extra, encoding="utf-8")
    reg = PersonaRegistry.load(force=True)
    assert reg.names() == ["my_role", "tester"]


def test_registry_invalid_user_persona_skipped(
    mock_builtins: list[tuple[str, str]],
    fake_home: Path,
) -> None:
    mock_builtins.append(("builtin:default.md", VALID_PERSONA))
    user_dir = fake_home / ".consult-mcp" / "personas"
    user_dir.mkdir(parents=True)
    (user_dir / "broken.md").write_text("no frontmatter\n", encoding="utf-8")
    reg = PersonaRegistry.load(force=True)
    assert "broken" not in reg.names()
    assert "tester" in reg.names()  # built-in still loads


def test_registry_get_unknown_raises_with_message(
    mock_builtins: list[tuple[str, str]],
) -> None:
    mock_builtins.append(("builtin:default.md", VALID_PERSONA))
    reg = PersonaRegistry.load(force=True)
    with pytest.raises(KeyError) as exc:
        reg.get("does_not_exist")
    msg = str(exc.value)
    assert "does_not_exist" in msg
    assert "tester" in msg


def test_registry_descriptions_returns_mapping(
    mock_builtins: list[tuple[str, str]],
) -> None:
    mock_builtins.append(("builtin:default.md", VALID_PERSONA))
    reg = PersonaRegistry.load(force=True)
    descs = reg.descriptions()
    assert "tester" in descs
    assert "test persona" in descs["tester"].lower()


def test_registry_singleton_caches(
    mock_builtins: list[tuple[str, str]],
) -> None:
    mock_builtins.append(("builtin:default.md", VALID_PERSONA))
    a = PersonaRegistry.load(force=True)
    b = PersonaRegistry.load()
    assert a is b
