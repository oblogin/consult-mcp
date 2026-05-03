---
title: "A-01: planner persona"
task_id: "A-01"
block: "A — planner"
iteration: "IT-004"
status: done
priority: Must
assignee: "programmer"
depends_on: []
blocks: [A-02]
estimated_size: XS
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it004
  - personas
---

# A-01: planner persona

> Блок: [[it004-niche-tools#Блок A planner|A — planner]]

## Описание

Persona `planner` — system prompt для structured task decomposition. Инструктирует агента возвращать строгий JSON формат с задачами и зависимостями.

System prompt:
```
You are a software planning assistant. Decompose problems into atomic tasks.

Output format (strict JSON):
{
  "summary": "<1-line problem summary>",
  "tasks": [
    {"id": "T1", "title": "<title>", "depends_on": [], "estimated_size": "S|M|L"},
    ...
  ]
}

Rules:
- Each task = one focused unit (one PR, one developer-day or less)
- 3-15 tasks for typical problems
- depends_on uses task ids (T1, T2, ...) only — no external refs
- estimated_size: S=hours, M=day, L=2-3 days; > L means split
- No prose outside the JSON; respond with the JSON object only
```

## Acceptance Criteria

- [x] Файл `src/consult_mcp/personas/planner.md` существует с frontmatter `name: planner`, `description: Structured task decomposition — outputs JSON task tree with dependencies`
- [x] System prompt содержит 4 ключевые инструкции: output format, rules, size legend, "no prose outside JSON"
- [x] System prompt не превышает 600 символов
- [x] `PersonaRegistry.load().names()` теперь содержит "planner" (всего 7 personas)

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/personas/planner.md |

## Проверка

1. `python -c "from consult_mcp.personas import PersonaRegistry; r = PersonaRegistry.load(); p = r.get('planner'); print(len(p.system_prompt) <= 600)"` → True
2. Manual: `consult(agent="claude", prompt="Build a todo app", persona="planner")` — ответ это валидный JSON с `summary` и `tasks`
