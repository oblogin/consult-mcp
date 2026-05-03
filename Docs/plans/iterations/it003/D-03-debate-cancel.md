---
title: "D-03: debate_cancel tool"
task_id: "D-03"
block: "D — Debate tools"
iteration: "IT-003"
status: done
priority: Must
assignee: "programmer"
depends_on: [A-03]
blocks: [G-01]
estimated_size: S
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it003
  - mcp
---

# D-03: debate_cancel tool

> Блок: [[it003-debate-async#Блок D Debate tools|D — Debate tools]]

## Описание

External cancel запрос. Bumps generation counter; loop в C-01 видит на следующей iteration и завершается с `terminated_by="cancel"`.

Подпись:
```python
@mcp.tool()
async def debate_cancel(debate_id: str) -> dict:
    """Request cancellation of a running debate. Returns immediately."""
```

Workflow:
1. `state = await DebateStore.get().get_by_id(debate_id)`
2. Если None → error type=not_found
3. Если state in {completed, cancelled, error} → return success с `already_finished=true`, `final_state=...`
4. `CancellationRegistry.get().request_cancel(debate_id)` — bump counter
5. Optional: `state.task_handle.cancel()` — hard kill через asyncio (тогда CancelledError будет caught в C-01 finally) — но это последний resort. В первой версии — только soft через counter
6. Return `{debate_id, requested_at: now, already_finished: false}`

Cancel — best effort. Loop может быть в середине CLI invocation (агент думает 60 секунд) — counter увидится только после возврата CLI. Это OK — пользователь смотрит status и видит что cancellation in progress.

## Acceptance Criteria

- [x] Файл `src/consult_mcp/tools/debate_cancel.py` содержит `@mcp.tool()` функцию
- [x] Unknown id → error type=not_found
- [x] Уже завершённый debate → success с `already_finished=true`, `final_state` из state
- [x] Активный debate → bump counter, return success
- [x] Через несколько секунд после cancel → debate_status показывает state=cancelled, terminated_by=cancel
- [x] Cancel дважды на одном id → второй раз `already_finished=true` если первый уже сработал, иначе counter++ (idempotent в смысле — финальный state = cancelled)
- [x] Логирование: `"debate_cancel: id={X} state_before={S}"`

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/tools/debate_cancel.py |
| Изменить | src/consult_mcp/tools/__init__.py |

## Проверка

1. Запустить debate, через 10 сек cancel → через ещё 60-120 сек (next turn boundary) → state=cancelled
2. Cancel на completed debate → success, already_finished=true
3. Cancel на nonexistent id → error type=not_found
