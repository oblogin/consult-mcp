---
title: "E-02: Archive read/write helpers"
task_id: "E-02"
block: "E — SQLite archive"
iteration: "IT-003"
status: done
priority: Must
assignee: "programmer"
depends_on: [E-01]
blocks: [D-01, D-04]
estimated_size: S
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it003
  - sqlite
---

# E-02: Archive read/write helpers

> Блок: [[it003-debate-async#Блок E SQLite archive|E — SQLite archive]]

## Описание

CRUD-операции над `debates` table.

API:
```python
class Archive:
    def save(self, state: DebateState) -> None: ...   # INSERT OR REPLACE
    def load(self, debate_id: str) -> DebateState | None: ...
    def list(self, *, limit: int = 20) -> list[dict]: ...   # summary rows, no transcript
    def delete(self, debate_id: str) -> bool: ...     # for cleanup; returns existed
```

`save` использует `state.to_archive_dict()` (A-01). Сериализует `transcript` как JSON. INSERT OR REPLACE для идемпотентности.

`load` парсит row → `DebateState.from_archive_dict()`. Returns None если id не найден.

`list` возвращает summary (без `transcript_json` — экономим memory) для `debate_list` tool.

Используем `aiosqlite` или wrapping sync sqlite3 в asyncio executor. Простой путь — sync sqlite3 (он быстрый для маленьких БД), executor wrap для consistency с async API:
```python
async def save(self, state):
    await asyncio.to_thread(self._save_sync, state)
```

Module-level singleton `_ARCHIVE = Archive()` для удобного импорта.

## Acceptance Criteria

- [x] Класс `Archive` в `src/consult_mcp/debate/archive.py` имеет методы: `save`, `load`, `list`, `delete`
- [x] Все методы async (через `asyncio.to_thread` обёртки sync sqlite3 calls)
- [x] `save` идемпотентен — INSERT OR REPLACE по primary key
- [x] `load` возвращает `DebateState | None`, восстановление через `from_archive_dict`
- [x] `list(limit=20)` возвращает summary list — bez `transcript`, sorted by started_at DESC
- [x] `delete` возвращает True если row был удалён, False если не существовал
- [x] Concurrent writes safe (sqlite3 lock + asyncio executor)
- [x] Module-level `_ARCHIVE` singleton с lazy init
- [x] Unit tests: save → load roundtrip, list ordering, delete idempotency, missing load returns None

## Файлы

| Действие | Путь |
|----------|------|
| Изменить | src/consult_mcp/debate/archive.py |

## Проверка

1. Roundtrip: `state` → `archive.save(state)` → `archive.load(state.id)` → equal (modulo task_handle)
2. List: 3 saves → `archive.list(limit=10)` returns 3 entries sorted by start
3. Delete существующего → True; повторный delete → False
4. Concurrent: 10 параллельных save с разными ids → все успешны
