# Persona file contract

This document fixes the format and runtime behaviour of persona markdown files
loaded by `consult_mcp.personas._parse_persona_file`. Every built-in persona
(`src/consult_mcp/personas/*.md`), every community persona
(`examples/personas/community/*.md`), and any user-authored persona under
`~/.consult-mcp/personas/*.md` MUST follow this contract.

The contract is the source of truth for `scripts/validate_personas.py` (the CI
gate added in IT-007/B-01) and for any third-party tooling that wants to
generate or audit personas.

## File shape

A persona file is a markdown document with **YAML frontmatter** followed by a
**body**:

```markdown
---
name: regex_explainer
description: Walks through a regex token-by-token and flags edge cases
version: "0.7.0"
tested: |
  2026-05-03 on claude+gemini.
  Canonical prompt: "Explain ^(?=.*\\d).{8,}$"
  Expected: identifies password policy, lookahead, length quantifier.
---

You are a regex explainer. Given a regular expression:
1. Tokenise it from left to right.
2. For each token, name it (e.g. "anchor", "lookahead", "quantifier"),
   say what it matches, and one example.
3. End with up to three edge cases that surprise readers (greedy backtracking,
   Unicode classes, anchors in multiline mode, etc.).

Be concrete. Use plain prose, no JSON.
```

## Required frontmatter fields

| Field | Type | Notes |
| --- | --- | --- |
| `name` | non-empty string | The handle used in `consult(persona=…)`. Must NOT collide with reserved built-in names (see below) |
| `description` | non-empty string | One-line summary shown in lists |

Both fields must be non-empty strings after `.strip()`. A YAML block where
either field is missing, `null`, or non-string causes the file to be **skipped
with a warning** at registry load time.

## Optional frontmatter fields

| Field | Type | Notes |
| --- | --- | --- |
| `version` | string | Persona version (e.g. `"0.7.0"`). Lets future `consult-mcp persona doctor` detect stale local copies. Currently informational |
| `source_sha` | string | Optional SHA for community personas; populated by release tooling |
| `tested` | string (multiline) | Manual-test record: when, on which agents, expected behaviour. **Replaces HTML comments in body** — see below. Lives in frontmatter so it does NOT pollute `system_prompt` |

Unknown frontmatter keys are ignored (forward-compat).

## Body

Everything after the closing `---` is the persona's **system prompt**, used
verbatim by the loader. Specifically:

```python
system_prompt = body.strip()  # see personas/__init__.py:88
```

Implications worth knowing:

- **HTML comments are NOT stripped.** `<!-- Tested 2026-05-03 -->` placed in the
  body becomes part of the system prompt, eats the length budget, and
  potentially confuses the agent. **Use `tested:` in frontmatter instead.**
- **Leading and trailing whitespace is trimmed.**
- An empty body (after trim) causes the file to be skipped with a warning.

## Length policy

| Audience | Soft target | Hard limit |
| --- | --- | --- |
| Built-in (`src/consult_mcp/personas/`) | ≤ 500 chars | enforced by review |
| Community (`examples/personas/community/`) | ≤ 500 chars preferred | **800 chars hard cap**, enforced by `scripts/validate_personas.py` |

Total file size for community personas should stay under **1500 bytes** to keep
the pack compact and copy-paste-friendly.

## Naming policy

Community persona names MUST NOT collide with reserved built-in names:

```text
default | architect | reviewer | researcher | researcher_current
coder   | skeptic   | planner
```

The validator hard-fails if a community file declares one of these names.
Rationale: user-dir copies override built-ins on name match
(`PersonaRegistry._build`); a community file silently shadowing a built-in
would surprise users after upgrade.

User-authored personas in `~/.consult-mcp/personas/` are **not** validated —
the user is free to override built-ins explicitly.

## Parser error matrix (current behaviour, frozen 2026-05-03)

`_parse_persona_file` (`personas/__init__.py:65-92`) returns `Persona | None`.
A `None` return means the file is skipped with a `WARNING` log line; the
registry continues loading other files.

| Input condition | Outcome | Log message |
| --- | --- | --- |
| File doesn't start with `---` | skip | `"missing or unterminated YAML frontmatter"` |
| No closing `---` line | skip | `"missing or unterminated YAML frontmatter"` |
| Frontmatter is invalid YAML | skip | `"invalid YAML frontmatter: …"` |
| Frontmatter parses to non-dict (e.g. a list) | skip | `"frontmatter must be a YAML mapping"` |
| `name` missing or non-string or empty after strip | skip | `"missing or non-string 'name' field"` |
| `description` missing or non-string or empty after strip | skip | `"missing or non-string 'description' field"` |
| Body is empty after `.strip()` | skip | `"persona body (system prompt) is empty"` |
| Otherwise | `Persona(name, description, system_prompt)` | (none) |

Persona registry never raises on a malformed file — it logs and moves on. The
validator script is what fails CI.

## User override semantics

`PersonaRegistry._build` loads built-ins first, then user-dir personas; later
writes win. A persona in `~/.consult-mcp/personas/foo.md` with `name: reviewer`
**replaces** the built-in `reviewer` for that user.

Community files in `examples/personas/community/` are **not** auto-loaded —
they are templates the user copies into `~/.consult-mcp/personas/` explicitly.

## Update policy

A persona copied from `examples/personas/community/` becomes a frozen snapshot
in the user's home directory. Upgrades to `consult-mcp` do NOT modify user
files. The `version:` frontmatter field gives future tooling enough metadata
to detect drift; a `consult-mcp persona doctor` command is on the backlog.

For now, communicate update intent through CHANGELOG entries. Users who want
the latest version of a community persona must re-copy.
