---
title: "A-02: In-memory store + lookup"
task_id: "A-02"
block: "A — State + cancellation"
iteration: "IT-003"
status: done
priority: Must
assignee: "programmer"
depends_on: [A-01]
blocks: [A-03, D-01, D-02, D-03, D-04]
estimated_size: S
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it003
  - state
---

# A-02: In-memory store + lookup

> Блок: [[it003-debate-async#Блок A State + cancellation|A — State + cancellation]]

## Описание

Singleton store активных debates. Обёртка над `dict[str, DebateState]` с thread-safe access (через `asyncio.Lock`) и lookup helpers.

```python
class DebateStore:
    _instance: "DebateStore | None" = None
    _lock: asyncio.Lock
    _debates: dict[str, DebateState]

    @classmethod
    def get(cls) -> "DebateStore": ...   # singleton

    async def add(self, state: DebateState) -> None: ...
    async def get_by_id(self, id: str) -> DebateState | None: ...
    async def remove(self, id: str) -> None: ...
    async def all(self, *, active_only: bool = False) -> list[DebateState]: ...
    async def cleanup_stale(self, max_age_seconds: float = 3600.0) -> int: ...
```

`cleanup_stale()` сканирует `_debates` и для каждого `state="running"` где `started_at` старше `max_age_seconds` — выставляет `state="error"`, `terminated_by="stale"`, `error_message`, и НЕ убивает task (она сама проверит cancellation flag в C-01). Возвращает количество affected.

`active_only=True` фильтрует по `state in {pending, running}`.

## Acceptance Criteria

- [x] Файл `src/consult_mcp/debate/state.py` содержит класс `DebateStore`
- [x] `DebateStore.get()` возвращает singleton (lazy init)
- [x] `add(state)` raises `ValueError` если `state.id` уже в store
- [x] `get_by_id(id)` возвращает `DebateState | None` (не raise)
- [x] `remove(id)` — noop если id не существует (idempotent)
- [x] `all(active_only=True)` возвращает только pending/running
- [x] `cleanup_stale()` помечает stale debates корректно, возвращает count
- [x] Все методы async и используют `asyncio.Lock` для serialize'ed access к `_debates`
- [x] Unit test: add + get_by_id + remove (idempotent) + all + cleanup_stale

## Файлы

| Действие | Путь |
|----------|------|
| Изменить | src/consult_mcp/debate/state.py |

## Проверка

1. `python -m pytest tests/test_debate_state.py -v` — все тесты passed
2. Concurrent add test: две корутины добавляют разные debate с одним lock — обе попадают в store
3. cleanup_stale на 5 debates где 2 running > 1 hour — возвращает `2`, эти debates теперь `state=error`
