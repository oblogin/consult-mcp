---
title: "A-02: planner tool"
task_id: "A-02"
block: "A — planner"
iteration: "IT-004"
status: done
priority: Must
assignee: "programmer"
depends_on: [A-01]
blocks: [D-01]
estimated_size: M
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it004
  - planner
---

# A-02: planner tool

> Блок: [[it004-niche-tools#Блок A planner|A — planner]]

## Описание

MCP-tool который запускает агента с persona "planner" и парсит JSON output в structured form.

Подпись:
```python
@mcp.tool()
async def planner(
    agent: str,
    problem: str,
    depth: str = "tree",   # "flat" | "tree"
    timeout_seconds: float | None = None,
) -> dict:
    """Decompose a problem into atomic tasks with dependencies."""
```

Workflow:
1. Валидация: agent в registry; depth in {"flat","tree"}
2. Префикс к prompt: depth="flat" → "Output a flat task list (depends_on=[]). Don't model dependencies."; depth="tree" → "Model task dependencies via depends_on. Aim for parallelizable tasks where possible."
3. Run with persona="planner" via `_common.run_with_persona`
4. Parse response — попытка JSON parse
5. Валидация structure: `tasks` list с правильными полями
6. Если parse fails или структура invalid — возвращаем raw text + `parse_error` flag (НЕ fail tool, у агента может быть partial output)

Bump version 0.4.0.

## Acceptance Criteria

- [x] Файл `src/consult_mcp/tools/planner.py` содержит `@mcp.tool()` функцию `planner`
- [x] Сигнатура соответствует описанию
- [x] Невалидный agent → error type=unknown_agent
- [x] depth не в {"flat","tree"} → error type=invalid_depth
- [x] Используется `run_with_persona(agent, prompt, persona_name="planner", ...)` из `_common.py`
- [x] JSON parse: ищет JSON object в ответе (fenced ```json или inline `{...}`)
- [x] Валидация: `tasks` массив, каждый task имеет `id`, `title`, `depends_on` (list), `estimated_size`
- [x] Parse fail → `{"status":"success","agent":...,"raw_response":..., "parse_error": True}` (status все ещё success — агент ответил)
- [x] Successful parse → `{"status":"success","agent":...,"plan": {"summary":...,"tasks":[...]}}`
- [x] depth="flat" → дополнительная post-validation что `depends_on=[]` для всех
- [x] Логирование: `"planner: agent=X depth=Y → tasks=N parse_ok=B"`
- [x] `pyproject.toml`: `version="0.4.0"`

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/tools/planner.py |
| Изменить | src/consult_mcp/tools/__init__.py |
| Изменить | pyproject.toml |

## Проверка

1. `tools/list` → запись planner
2. Real `planner(agent="claude", problem="Build a CLI todo app")` → status=success, plan.tasks непустой
3. Каждый task имеет id "T1"/"T2"/.., title непустой
4. Если агент вернул не-JSON → status=success, parse_error=true, raw_response доступен
5. depth="flat" → все tasks с depends_on=[]
