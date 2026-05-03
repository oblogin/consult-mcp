---
title: "C-01: apilookup tool + researcher_current persona"
task_id: "C-01"
block: "C — apilookup"
iteration: "IT-004"
status: done
priority: Should
assignee: "programmer"
depends_on: []
blocks: [D-01]
estimated_size: S
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it004
  - apilookup
---

# C-01: apilookup tool + researcher_current persona

> Блок: [[it004-niche-tools#Блок C apilookup|C — apilookup]]

## Описание

Tool который заставляет агента вытянуть актуальную документацию по library/SDK/API. Default agent = Gemini (у него web search через `--yolo`). Persona "researcher_current" инструктирует обращать внимание на сегодняшний год (избегать stale training data).

Подпись:
```python
@mcp.tool()
async def apilookup(
    query: str,
    agent: str = "gemini",
    timeout_seconds: float | None = None,
) -> dict:
    """Look up current documentation for an API/library/SDK using web search."""
```

Persona "researcher_current" system prompt:
```
You are a research assistant. The user wants CURRENT (this year's) information.

Rules:
- Always check publication dates; prefer the most recent docs
- Cite sources with URLs and dates
- Flag if you can only find information older than 1 year
- Note any deprecation warnings or upcoming breaking changes
- If you have web search available, use it; otherwise note that you're answering from training data
```

Workflow tool:
1. Валидация: agent в registry; query непустой
2. Префикс к prompt: `f"# API/SDK Lookup\n\nQuery: {query}\n\nProvide current (this year's) information. Cite sources with URLs and dates."`
3. Run with persona="researcher_current" via `run_with_persona`
4. Return success/error в стандартном формате

## Acceptance Criteria

- [x] Файл `src/consult_mcp/tools/apilookup.py` содержит `@mcp.tool()` функцию `apilookup`
- [x] Файл `src/consult_mcp/personas/researcher_current.md` существует с frontmatter
- [x] researcher_current system prompt содержит 5 ключевых инструкций (current year, sources, deprecation, web search, training data)
- [x] System prompt < 500 символов
- [x] Default agent = "gemini" (web search через yolo)
- [x] Empty query → error type=empty_query
- [x] Использует `run_with_persona(agent, prompt, persona_name="researcher_current")`
- [x] `PersonaRegistry.load().names()` теперь содержит "researcher_current" (всего 8 personas)
- [x] Логирование: `"apilookup: agent=X query_len=N → status=Y"`

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/tools/apilookup.py |
| Создать  | src/consult_mcp/personas/researcher_current.md |
| Изменить | src/consult_mcp/tools/__init__.py |

## Проверка

1. `tools/list` → запись apilookup
2. Real test: `apilookup(query="What is the latest Anthropic Python SDK version and breaking changes?")` через Gemini — ответ содержит даты 2026, ссылки на docs
3. apilookup на claude — работает но без web search (вернёт training-data answer + flag)
4. Empty query → error
