---
title: "A-01: plan-tree → markdown renderer"
task_id: "A-01"
block: "A — Композитный тул"
iteration: "IT-010"
status: done
priority: Must
assignee: "programmer"
depends_on: []
blocks: [A-02]
estimated_size: XS
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it010
  - delegate_implementation
---

# A-01: plan-tree → markdown renderer

> Блок: [[it010-delegate-implementation#Блок A Композитный тул|A — Композитный тул]]

## Описание

Чистая утилитарная функция: принимает структуру результата `planner` тула (`{summary, tasks: [{id, title, depends_on, estimated_size}, ...]}`) и рендерит её в markdown plan-text, который пойдёт в `implement` как параметр `plan`.

Никакого LLM, без сетевых вызовов. Pure function, тестируется юнит-тестами.

Подпись:
```python
def render_plan_to_markdown(plan: dict) -> str:
    """Render a planner-tool output into a markdown plan suitable for implement()."""
```

Формат вывода (пример для tree depth):

```markdown
# Implementation plan

> Decompose: <summary if present>

## Tasks

### T1 — Add Pydantic model for HealthCheck (size: XS)
- depends_on: —

### T2 — Wire route GET /healthz (size: S)
- depends_on: T1

### T3 — Add unit test for /healthz (size: S)
- depends_on: T2
```

Если `tasks` пустой → возврат `"# Implementation plan\n\n_No tasks emitted by planner._\n"` (НЕ raise — caller сам решит что делать).

## Acceptance Criteria

- [ ] Файл `src/consult_mcp/tools/_plan_renderer.py` содержит `render_plan_to_markdown(plan: dict) -> str`
- [ ] Принимает результат `planner` тула (см. `tools/planner.py`) — формат `{"summary": str | None, "tasks": [...]}` ИЛИ `{"plan": {...}}` (вложенная форма из текущего MCP wrapper); поддерживает оба
- [ ] `tasks` пустой → выдаёт plan с пометкой "No tasks emitted by planner"
- [ ] Каждый task: header `### {id} — {title} (size: {estimated_size})`
- [ ] Если `depends_on` пустой → `"- depends_on: —"`; иначе `"- depends_on: {comma-joined}"`
- [ ] Невалидные task'и (отсутствует `id` или `title`) — пропускаются с warning в log; функция не raise
- [ ] 100% pure: никаких side effects, никаких I/O, можно вызывать в тестах без mock'ов

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/tools/_plan_renderer.py |

## Проверка

1. Юнит-тест: tree-формат с 3 tasks → ожидаемая markdown структура
2. Юнит-тест: empty `tasks=[]` → output содержит "No tasks emitted"
3. Юнит-тест: task без `estimated_size` → header `(size: ?)` или skip размер блок
4. Юнит-тест: вложенный `{"plan": {"tasks": [...]}}` парсится так же как `{"tasks": [...]}`
