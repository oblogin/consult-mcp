---
title: "E-01: SQLite schema + migration"
task_id: "E-01"
block: "E — SQLite archive"
iteration: "IT-003"
status: done
priority: Must
assignee: "programmer"
depends_on: [A-01]
blocks: [D-01, E-02]
estimated_size: S
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it003
  - sqlite
---

# E-01: SQLite schema + migration

> Блок: [[it003-debate-async#Блок E SQLite archive|E — SQLite archive]]

## Описание

SQLite-архив для finished debates. Простая schema — одна таблица `debates`, JSON-сериализованный transcript для удобства.

Схема:
```sql
CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL);
INSERT OR IGNORE INTO schema_version VALUES (1);

CREATE TABLE IF NOT EXISTS debates (
    debate_id TEXT PRIMARY KEY,
    state TEXT NOT NULL,
    agents TEXT NOT NULL,           -- JSON array
    topic TEXT NOT NULL,
    persona TEXT NOT NULL,
    max_turns INTEGER NOT NULL,
    history_window INTEGER NOT NULL,
    terminator_spec TEXT NOT NULL,  -- JSON or string
    started_at TEXT NOT NULL,       -- ISO 8601
    finished_at TEXT,               -- ISO 8601 or NULL
    terminated_by TEXT,
    turn_count INTEGER NOT NULL,
    transcript_json TEXT NOT NULL,  -- JSON array of DebateTurn
    error_message TEXT
);

CREATE INDEX IF NOT EXISTS idx_debates_started_at ON debates(started_at DESC);
CREATE INDEX IF NOT EXISTS idx_debates_state ON debates(state);
```

`Archive` class с методом `_init_schema(self)` который выполняет CREATE TABLE IF NOT EXISTS на каждом startup. Для миграций (v2+) — сравнение `schema_version` и применение patches.

Путь к БД: `~/.consult-mcp/archive.db`. Создаётся parent dir при первой записи.

## Acceptance Criteria

- [x] Файл `src/consult_mcp/debate/archive.py` содержит класс `Archive`
- [x] `Archive.__init__(db_path: Path | None = None)` — default `~/.consult-mcp/archive.db`
- [x] При первой записи parent dir создаётся через `mkdir(parents=True, exist_ok=True)`
- [x] `_init_schema()` выполняется в `__init__`, idempotent (CREATE IF NOT EXISTS)
- [x] schema_version == 1 заносится; при будущем upgrade path для v2+ оставлен hook
- [x] Все 13 полей из схемы корректно заполняются
- [x] Index на started_at DESC существует (для эффективного debate_list)
- [x] Unit test: создать temporary DB, инициализировать → таблица `debates` существует, schema_version=1

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/debate/archive.py |

## Проверка

1. `python -c "from consult_mcp.debate.archive import Archive; a = Archive('/tmp/test.db'); print('ok')"` → создаётся БД
2. `sqlite3 /tmp/test.db ".schema"` → таблица debates с правильными колонками
3. `sqlite3 /tmp/test.db "SELECT version FROM schema_version"` → 1
