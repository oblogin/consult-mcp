---
title: "D-02: debate_status tool"
task_id: "D-02"
block: "D — Debate tools"
iteration: "IT-003"
status: done
priority: Must
assignee: "programmer"
depends_on: [A-02]
blocks: [G-01]
estimated_size: S
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it003
  - mcp
---

# D-02: debate_status tool

> Блок: [[it003-debate-async#Блок D Debate tools|D — Debate tools]]

## Описание

Polling-tool. Возвращает текущее состояние debate'а — для активных это snapshot transcript'а, для завершённых — финальный результат.

Подпись:
```python
@mcp.tool()
async def debate_status(debate_id: str) -> dict:
    """Get current status of a debate (pending/running/completed/cancelled/error)."""
```

Workflow:
1. `state = await DebateStore.get().get_by_id(debate_id)`
2. Если None — пробуем `archive_load(debate_id)` (E-02). Если нашли — возвращаем со state=completed (был cleared from memory)
3. Если ничего — return error type=not_found
4. Returns: `{state, debate_id, agents, topic, started_at, finished_at?, terminated_by?, turn_count, transcript: [...], error_message?}`

В active state transcript партиальный (текущее количество turns). В completed/cancelled/error — финальный.

## Acceptance Criteria

- [x] Файл `src/consult_mcp/tools/debate_status.py` содержит `@mcp.tool()` функцию
- [x] Lookup сначала в memory, потом в archive — для completed cases
- [x] Unknown id → error type=not_found
- [x] Response содержит: `debate_id`, `state`, `agents`, `topic`, `started_at`, `finished_at` (или null), `terminated_by` (или null), `turn_count`, `transcript`
- [x] `transcript` — массив serialized DebateTurn (без `task_handle`)
- [x] Для error state — добавляется `error_message`
- [x] Idempotent — multiple calls на одном id дают согласованный result (modulo transcript growth для running)
- [x] Логирование DEBUG: `"debate_status: id={X} state={S} turn_count={N}"`

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/tools/debate_status.py |
| Изменить | src/consult_mcp/tools/__init__.py |

## Проверка

1. После debate_start → debate_status → state in {pending, running}
2. Через 30 сек → state=running, transcript содержит хотя бы 1 turn
3. Через несколько минут → state=completed, transcript полный
4. После рестарта сервера → debate_status (id из архива) → возвращает completed result из SQLite
5. `debate_status(debate_id="nonexistent")` → error type=not_found
