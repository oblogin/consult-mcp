---
title: "C-02: 5 built-in personas"
task_id: "C-02"
block: "C — Persona system"
iteration: "IT-001"
status: done
priority: Must
assignee: "programmer"
depends_on: [C-01]
blocks: [D-02]
estimated_size: M
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it001
  - personas
---

# C-02: 5 built-in personas

> Блок: [[it001-mvp-consult#Блок C Persona system|C — Persona system]]

## Описание

Пять стартовых персон в `src/consult_mcp/personas/`. Каждая — markdown с YAML frontmatter (схема из C-01). Цель: покрыть базовые use cases второго мнения сразу из коробки.

**default** — нейтральный helpful assistant. Используется когда `persona` не указана.

**architect** — фокус на дизайне, архитектурных trade-offs, modularity, future-proofing. "Какой подход выбрать", "как разбить систему".

**reviewer** — фокус на code review: bugs, edge cases, security, readability, conventions. Возвращает severity-tagged findings когда дают код.

**researcher** — фокус на discovery: "что используют другие проекты", "какие best practices", "какие альтернативы". Поощряет цитирование источников и ссылки.

**coder** — фокус на implementation: точный код, минимально достаточный, без over-engineering. "Реализуй X", "покажи как".

Каждая persona — 30-100 слов system prompt. Стиль: imperative directives, no boilerplate. Опираемся на industry best practices (Anthropic Constitutional AI guidelines, OpenAI prompt engineering guide).

## Acceptance Criteria

- [x] Файл `src/consult_mcp/personas/default.md` существует с frontmatter `name: default`, `description: Neutral, helpful assistant for general consultation`
- [x] Файл `src/consult_mcp/personas/architect.md` — фокус на дизайн и trade-offs, 30-100 слов prompt
- [x] Файл `src/consult_mcp/personas/reviewer.md` — фокус на code review, инструктирует возвращать severity-tagged findings
- [x] Файл `src/consult_mcp/personas/researcher.md` — фокус на discovery, поощряет ссылки и цитирование
- [x] Файл `src/consult_mcp/personas/coder.md` — фокус на минимальный практичный код
- [x] Все 5 файлов проходят парсинг через `_parse_persona_file` (валидный frontmatter)
- [x] `PersonaRegistry.load().names()` возвращает все 5
- [x] Каждая persona имеет смысловой description (3-15 слов, без маркетинга)
- [x] System prompt каждой persona не превышает 500 символов (разумная экономия токенов)
- [x] Ни одна persona не содержит instruction'ов типа "you are an AI" (избыточно — инструмент уже знает)

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/personas/default.md |
| Создать  | src/consult_mcp/personas/architect.md |
| Создать  | src/consult_mcp/personas/reviewer.md |
| Создать  | src/consult_mcp/personas/researcher.md |
| Создать  | src/consult_mcp/personas/coder.md |

## Проверка

1. `python -c "from consult_mcp.personas import PersonaRegistry; r = PersonaRegistry.load(); [print(n, '-', r.get(n).description) for n in r.names()]"` — выводит 5 строк с именами и описаниями
2. Sanity check: `len(r.get("architect").system_prompt) < 500` для всех 5
3. Manual review: каждая persona при ручном применении в Claude/Gemini даёт ожидаемый стиль ответа (1 проба на каждую)
