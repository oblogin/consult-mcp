---
title: "D-04: debate_list + debate_replay"
task_id: "D-04"
block: "D — Debate tools"
iteration: "IT-003"
status: done
priority: Should
assignee: "programmer"
depends_on: [A-02, E-02]
blocks: [G-01]
estimated_size: S
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it003
  - mcp
---

# D-04: debate_list + debate_replay

> Блок: [[it003-debate-async#Блок D Debate tools|D — Debate tools]]

## Описание

Два utility-тула:

**`debate_list(active_only: bool = False, limit: int = 20)`** — возвращает summary массив всех debates (memory + archive), отсортированных по `started_at` desc. Active_only=True — только pending/running. Limit clamps к 100.

**`debate_replay(debate_id: str)`** — full transcript из архива (для completed debates которые уже cleared from memory). Если в memory тоже есть — возвращаем актуальную версию (memory wins).

Структура list response:
```python
{"debates": [
    {"debate_id": ..., "state": ..., "agents": ..., "topic": ..., 
     "started_at": ..., "finished_at": ..., "turn_count": ..., 
     "terminated_by": ...}
], "total": N, "active": K}
```

Replay response — то же что debate_status (full state с transcript).

## Acceptance Criteria

- [x] Файл `src/consult_mcp/tools/debate_list.py` содержит `debate_list` tool
- [x] Файл `src/consult_mcp/tools/debate_replay.py` содержит `debate_replay` tool
- [x] `debate_list` возвращает merged list из memory + archive, sort desc by started_at
- [x] `debate_list(active_only=True)` исключает archive (только in-memory с pending/running)
- [x] `limit` clamps к [1, 100]
- [x] `debate_replay(id)` — memory first, fallback на archive
- [x] Unknown id для replay → error type=not_found
- [x] Replay response = same format as debate_status (full state)

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/tools/debate_list.py |
| Создать  | src/consult_mcp/tools/debate_replay.py |
| Изменить | src/consult_mcp/tools/__init__.py |

## Проверка

1. После 3 разных debates → debate_list returns 3 entries, sorted by start time
2. debate_list(active_only=True) во время running debate → включает только running
3. После рестарта сервера → debate_list возвращает completed debates из archive
4. debate_replay на archived id → full transcript восстановлен
