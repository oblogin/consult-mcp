---
title: "A-03: Cancellation generation counter"
task_id: "A-03"
block: "A — State + cancellation"
iteration: "IT-003"
status: done
priority: Must
assignee: "programmer"
depends_on: [A-02]
blocks: [C-01, D-03]
estimated_size: S
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it003
  - cancellation
---

# A-03: Cancellation generation counter

> Блок: [[it003-debate-async#Блок A State + cancellation|A — State + cancellation]]

## Описание

Per-debate cancellation flag через generation counter. Паттерн заимствован из `MultiAgentTools.cpp`: каждый debate при старте делает snapshot глобального counter'а; внешний `debate_cancel(id)` — bump'ает локальный counter этого debate; loop в C-01 проверяет `current > snapshot` и аборт.

В отличие от XRayCopilot который использует ОДИН глобальный counter (cancel всех debates сразу), нам нужен per-id counter — иначе нельзя cancel один debate не задев другой.

```python
class CancellationRegistry:
    _generations: dict[str, int]  # debate_id → counter

    def snapshot(self, id: str) -> int: ...    # current value (for loop start)
    def request_cancel(self, id: str) -> None: ...  # bump by 1
    def is_cancelled_since(self, id: str, snapshot: int) -> bool: ...
    def release(self, id: str) -> None: ...    # remove entry to prevent memory leak
```

Также asyncio-task cancellation (через `task_handle.cancel()` в DebateStore.remove) — но это hard kill, которому loop не успеет cleanup. Generation counter — soft signal, loop сам видит и завершается с `terminated_by="cancel"`.

## Acceptance Criteria

- [x] Файл `src/consult_mcp/debate/state.py` содержит класс `CancellationRegistry`
- [x] `CancellationRegistry.get()` — singleton
- [x] `snapshot(id)` возвращает текущее значение counter'а; если id новый — инициализирует 0
- [x] `request_cancel(id)` атомарно bump'ает counter; safe для concurrent calls (используем lock)
- [x] `is_cancelled_since(id, snapshot)` возвращает True если `_generations[id] > snapshot`
- [x] `release(id)` удаляет entry из `_generations` — idempotent (no-op если id отсутствует)
- [x] `DebateStore.remove(id)` (A-02) вызывает `CancellationRegistry.get().release(id)` — предотвращает memory leak от завершённых debates
- [x] Unit test: snapshot=0, request_cancel, is_cancelled_since(0) → True; is_cancelled_since(1) → False
- [x] Unit test: release after multiple cancels — entry удалена, повторный snapshot после release начинается с 0
- [x] Concurrent test: 5 параллельных request_cancel — counter увеличивается ровно на 5

## Файлы

| Действие | Путь |
|----------|------|
| Изменить | src/consult_mcp/debate/state.py |

## Проверка

1. `python -m pytest tests/test_cancellation.py -v` — все passed
2. Concurrency test: `await asyncio.gather(*[reg.request_cancel("x") for _ in range(10)])` → `_generations["x"] == 10`
