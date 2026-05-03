---
title: "A-01: debate_export tool with markdown + json formats"
task_id: "A-01"
block: "A — Implementation"
iteration: "IT-006"
status: done
priority: Must
assignee: "programmer"
depends_on: []
blocks: [B-01]
estimated_size: M
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it006
  - export
---

# A-01: debate_export tool with markdown + json formats

> Блок: [[it006-markdown-export#Блок A Implementation|A — Implementation]]

> **Версия 1.1 (2026-05-03):** добавлены требования по running-state, stable ExportPayload schema, YAML/Markdown injection защите, size limits после ревью совета (claude+codex+gemini). Estimated_size повышен до M (с S).

## Описание

MCP tool `debate_export(debate_id, format)` который читает state из memory или archive, **нормализует** через `DebateExportState` layer (handles legacy archive shapes без `duration`/`error_message`), и форматирует в markdown (default) или json.

**Markdown структура:**
- YAML frontmatter (через `yaml.safe_dump`, не f-string) с metadata (`debate_id`, `state`, `started_at`, `finished_at`, `agents`, `max_turns`, `terminated_by`, `turn_count`, `schema_version: 1`)
- `# <topic>` heading (topic экранируется — leading `# `, `:`, newlines)
- Numbered sections per turn: `## Turn N — <agent_name>` (failed turns: `## Turn N — <agent> (FAILED)`); duration в metadata блоке
- Failed turns: callout `> **FAILED:** <error_message>` (newlines в error_message заменяются на `\n`, без emoji в синтаксисе)
- Body turn'ов выводится **как есть** (без attempted escape) — границы turn'ов держатся фиксированным heading'ом, не escape'ом content'а

**JSON структура (stable schema):**
```python
{
    "schema_version": 1,
    "debate_id": str,
    "state": Literal["running", "completed", "failed", "cancelled"],
    "started_at": str,
    "finished_at": str | None,           # null для running
    "agents": list[str],
    "max_turns": int,
    "terminated_by": str | None,         # null для running
    "turn_count": int,
    "topic": str,
    "turns": [
        {
            "n": int,
            "agent": str,
            "started_at": str,
            "duration_seconds": float | None,
            "status": Literal["success", "error"],
            "body": str,                  # truncated если truncate_body_chars
            "error_message": str | None,
        }, ...
    ],
    "source": Literal["memory", "archive"],
}
```

**НЕ** копирует shape `debate_status` — у него live-poll поля (`next_agent`, `pending_turn`) которые в архиве бессмысленны.

## Acceptance Criteria

### Контракт + сигнатура

- [ ] Файл `src/consult_mcp/tools/debate_export.py` содержит `@mcp.tool()` функцию `debate_export`
- [ ] Сигнатура: `debate_export(debate_id: str, format: str = "md", truncate_body_chars: int | None = None) -> dict`
- [ ] format должен быть "md" или "json" — иначе error type=invalid_format
- [ ] Lookup: memory first → archive fallback (как в debate_status/replay)
- [ ] Unknown debate_id → error type=not_found

### Running/incomplete state

- [ ] Export **разрешён** для любого state (`running`, `completed`, `failed`, `cancelled`)
- [ ] `finished_at` и `terminated_by` — `null` (валидный YAML) если debate ещё не завершён
- [ ] Для running debate в markdown добавляется callout `> ⚠️ Debate is still running — this is a snapshot at <timestamp>.` под frontmatter
- [ ] `state` поле явно присутствует в frontmatter (всегда)

### Stable JSON schema

- [ ] format="json" возвращает `ExportPayload` shape со всеми полями из таблицы выше
- [ ] **Не** копирует поля из `debate_status` напрямую — отдельный shape с `schema_version: 1`
- [ ] Если в будущем shape расширяется → bump `schema_version`. Текущие consumers могут полагаться на v1

### Injection-safety

- [ ] Frontmatter генерируется через `yaml.safe_dump(meta, default_flow_style=False)` — **НЕ** ручной f-string
- [ ] User-controlled поля (`agent_name`, `error_message`, `topic`, body) проходят через safe_dump для frontmatter; для markdown body выводятся as-is с защитой границ через фиксированные heading'и
- [ ] `error_message` для failed turn callout — newlines заменяются на `\n` (не разрывают callout)
- [ ] Topic с символами `:`, `\n`, `---`, `#` корректно сериализуется в frontmatter

### Memory/archive normalization

- [ ] `DebateExportState.from_state(state, source)` — единая нормализация для memory и archive
- [ ] Missing fields в archived legacy debates (`duration`, `error_message`) → `None` (не KeyError)
- [ ] `source` поле в JSON (memory|archive) для отладки

### Size limits

- [ ] `truncate_body_chars: int | None = None` — если установлен, body каждого turn обрезается до N символов с суффиксом `... (truncated)`
- [ ] Hard limit: total response size > 5MB → error type=`payload_too_large` с подсказкой использовать `truncate_body_chars`
- [ ] Логирование: `"debate_export: id=X format=Y bytes=N truncated=B"`

### Failed turn UX

- [ ] `## Turn N — <agent> (FAILED)` для failed turns (без `(took Xs)`)
- [ ] Callout: `> **FAILED:** <error_message>` (без emoji в синтаксисе для совместимости с plain markdown)
- [ ] Documented в README что callouts оптимизированы под GFM/Obsidian

### Versioning + тесты

- [ ] Регистрация в `tools/__init__.py`
- [ ] `pyproject.toml`: version = "0.6.0"
- [ ] Unit tests: **≥ 11 кейсов** (расширено с 6):
  1. markdown happy path completed debate
  2. json roundtrip — output парсится через `yaml.safe_load` и матчит ExportPayload schema
  3. failed turn callout (newlines в error_message)
  4. running debate snapshot — `state=running`, `finished_at: null`, callout под frontmatter
  5. cancelled debate export
  6. unknown debate_id → not_found
  7. invalid format → invalid_format
  8. **YAML injection:** topic с `:` и `\n` и `---` — frontmatter валидируется через `yaml.safe_load`, поля корректны
  9. **MD injection:** body c `## Turn 99 — fake` и unclosed ```` ``` ```` — структура документа сохраняется
  10. empty transcript (0 turns) — валидный markdown
  11. archive-only debate с legacy schema (missing `duration`) — нормализация работает, рендер не падает
  12. truncate_body_chars=100 — bodies обрезаны
  13. payload_too_large error на огромном transcript

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/tools/debate_export.py |
| Создать  | src/consult_mcp/debate/export_state.py (DebateExportState normalization) |
| Создать  | tests/test_tool_debate_export.py |
| Изменить | src/consult_mcp/tools/__init__.py |
| Изменить | pyproject.toml |
| Изменить | src/consult_mcp/__init__.py (`__version__`) |

## Проверка

1. `pytest tests/test_tool_debate_export.py -v` — все ≥ 11 passed
2. `tools/list` MCP request возвращает запись `debate_export`
3. Real test (если есть archived debate): `debate_export(id, format="md")` возвращает markdown с frontmatter; `yaml.safe_load(frontmatter)` успешен; копипаст в Obsidian рендерится правильно
4. Real test running debate: `debate_export(running_id, format="md")` возвращает snapshot с `state: running` и явной пометкой
5. `debate_export(huge_id)` → error type=payload_too_large; повторный вызов с `truncate_body_chars=500` → success
