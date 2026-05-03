---
title: "IT-006: Markdown export tool — render archived debates as portable .md"
iteration_id: "IT-006"
version: "1.1"
status: done
date_created: "2026-05-03"
date_completed: "2026-05-03"
author: "claude"
estimated_effort: "4-5 hours (~2 atomic tasks)"
depends_on: [IT-003]
tags:
  - plan
  - iteration
  - export
  - markdown
  - consult-mcp
---

# IT-006: Markdown export tool

> **Версия 1.1 (2026-05-03):** scope требований существенно расширен после ревью совета (claude+codex+gemini). Estimated effort повышен с 2ч до 4-5ч. Подробности — в принятых решениях ниже и в обновлённом A-01.

## Контекст

**Что есть сейчас:**
- `debate_replay(id)` возвращает full transcript как JSON через MCP
- Архив SQLite живёт в `~/.consult-mcp/archive.db`
- Чтобы прочитать debate в редакторе/Obsidian/чём угодно — пользователь должен сам форматить JSON
- Memory и archived debates могут иметь различающийся schema (legacy записи без `duration`/`error_message`)

**Чего НЕ существует:**
- Tool/команды экспорта в человеко-читаемый markdown
- Stable export schema (контракт programmatic consumers)
- Защиты от YAML/Markdown injection через user-controlled поля
- Обработки size limits (MCP transport обычно лимит 1MB)

**Цель:**
По завершении IT-006 у пользователя есть `debate_export(debate_id, format="md"|"json", truncate_body_chars=None)` MCP-tool, который:
1. Экспортирует debate в любом state (`running`/`completed`/`failed`/`cancelled`) — для running явно помечает snapshot
2. Возвращает stable JSON `ExportPayload` со `schema_version: 1` (НЕ копирует shape `debate_status`)
3. Безопасно сериализует frontmatter через `yaml.safe_dump` (защита от injection через topic/agent name/error message)
4. Поддерживает `truncate_body_chars` + hard limit `payload_too_large` для огромных transcripts
5. Нормализует memory/archive расхождения через `DebateExportState` layer

---

## Принятые решения

| # | Вопрос | Решение |
|---|--------|---------|
| 1 | Новый tool или флаг debate_replay? | Новый `debate_export` — чистый API для будущих форматов (html/pdf), `debate_replay` остаётся для machine consumption |
| 2 | Frontmatter структура (1.1) | YAML с полями: `debate_id`, `state`, `started_at`, `finished_at` (nullable для running), `agents`, `max_turns`, `terminated_by` (nullable), `turn_count`, `topic`, `schema_version: 1`. Сериализуется через `yaml.safe_dump`, не f-string |
| 3 | Форматирование turns | `## Turn N — agent_name` (для failed: `(FAILED)` суффикс). Duration и status в metadata блоке под heading'ом |
| 4 | Failed turns | Callout `> **FAILED:** <error_message>` без emoji в синтаксисе (plain markdown совместимость). Newlines в error_message заменяются на `\n` |
| 5 | Сохранять в файл? | Нет — tool возвращает текст, caller сам пишет куда хочет |
| 6 | JSON shape (1.1) | **Stable** `ExportPayload` со `schema_version: 1` — НЕ копирует `debate_status`. Future bumps schema_version при breaking changes |
| 7 | Running-state export (1.1) | Разрешён для любого state. `finished_at: null`, `terminated_by: null`, callout `> ⚠️ Debate is still running...` под frontmatter в markdown |
| 8 | Injection защита (1.1) | Frontmatter через `yaml.safe_dump`, body выводится as-is но границы держатся фиксированными heading'ами; `error_message` newlines escape для callout |
| 9 | Size limits (1.1) | `truncate_body_chars: int \| None = None` параметр + hard limit 5MB → `payload_too_large` error |
| 10 | Memory/archive normalization (1.1) | `DebateExportState.from_state(state, source)` единая нормализация. Missing fields → `None` (не KeyError) |
| 11 | Versioning | Bump к `0.6.0` (semver MINOR — добавление tool) |

---

## Обзор блоков

| Блок | Название | Задач | Зависит от | Исполнитель |
|------|----------|:-----:|------------|-------------|
| A    | debate_export tool + tests | 1 | IT-003 | programmer |
| B    | Docs | 1 | A | programmer |
| **Итого** | | **2** | | |

---

## Блок A: Implementation

Тонкий тул: lookup state → нормализация через `DebateExportState` → форматирование в markdown/json → return строкой/dict.

| Задача | Название | Размер | Зависит от | Блокирует |
|--------|----------|:------:|------------|-----------|
| [A-01](./it006/A-01-debate-export-tool.md) | debate_export tool with markdown + json | M | -- | B-01 |

---

## Блок B: Docs

| Задача | Название | Размер | Зависит от | Блокирует |
|--------|----------|:------:|------------|-----------|
| [B-01](./it006/B-01-docs.md) | README + CHANGELOG | XS | A-01 | -- |

---

## Граф зависимостей

```
A-01 ── B-01
```

---

## Затронутые файлы

```
C:/Users/oblog/.consult-mcp/
├── src/consult_mcp/
│   ├── tools/
│   │   └── debate_export.py            (A-01)
│   └── debate/
│       └── export_state.py             (A-01: DebateExportState normalization)
├── tests/
│   └── test_tool_debate_export.py      (A-01: ≥ 11 tests)
├── README.md                           (B-01)
├── CHANGELOG.md                        (B-01)
└── pyproject.toml                      (A-01: bump to 0.6.0)
```

---

## MVP Scope

- `debate_export(debate_id, format="md")` возвращает markdown-document с safe-dumped frontmatter
- `debate_export(debate_id, format="json")` возвращает stable `ExportPayload` со `schema_version: 1`
- Любой state поддерживается; running помечается callout'ом
- YAML/MD injection защита: yaml.safe_dump для frontmatter, фиксированные heading границы
- `truncate_body_chars` параметр + `payload_too_large` guard для больших transcript
- Memory/archive normalize layer
- ≥ 11 unit tests включая injection vectors, running state, large payload, legacy archive shape
- README показывает example invocation + expected output snippet

## Полная версия (после MVP)

- HTML export (для embedding в web pages)
- PDF export через `weasyprint` (heavyweight, optional dep)
- Bulk export — массивный debate_ids → один archive .zip
- Streaming export для гигантских transcripts (если payload_too_large становится частым кейсом)
- `schema_version: 2` — если потребуется breaking change в JSON shape (например group nested debates)
