---
title: "B-03: skeptic persona"
task_id: "B-03"
block: "B — consensus + challenge"
iteration: "IT-002"
status: done
priority: Must
assignee: "programmer"
depends_on: []
blocks: [B-02]
estimated_size: XS
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it002
  - personas
---

# B-03: skeptic persona

> Блок: [[it002-specialized-tools#Блок B consensus + challenge|B — consensus + challenge]]

## Описание

Шестая built-in persona — `skeptic`. Используется только тулом `challenge` (B-02). System prompt инструктирует находить слабые места любого утверждения, не соглашаться рефлексивно, искать edge cases и counter-evidence.

## Acceptance Criteria

- [x] Файл `src/consult_mcp/personas/skeptic.md` существует с frontmatter `name: skeptic`, `description: Anti-sycophancy reviewer — finds weaknesses, edge cases, counter-arguments`
- [x] System prompt содержит инструкции: "find weaknesses", "don't reflexively agree", "consider edge cases", "name specific risks not vague concerns"
- [x] System prompt не превышает 500 символов
- [x] `PersonaRegistry.load().names()` теперь содержит `"skeptic"` (всего 6 personas)

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/personas/skeptic.md |

## Проверка

1. `python -c "from consult_mcp.personas import PersonaRegistry; r = PersonaRegistry.load(); print('skeptic' in r.names())"` → `True`
2. Manual test: `consult(agent="claude", prompt="GAS is always the right choice", persona="skeptic")` — ответ содержит counter-arguments
