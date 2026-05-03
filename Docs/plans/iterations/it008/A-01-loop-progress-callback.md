---
title: "A-01: Loop accepts progress_callback"
task_id: "A-01"
block: "A — FastMCP Context integration"
iteration: "IT-008"
status: done
priority: Must
assignee: "programmer"
depends_on: []
blocks: [A-02, B-01]
estimated_size: S
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it008
  - streaming
---

# A-01: Loop accepts progress_callback

> Блок: [[it008-streaming#Блок A FastMCP Context integration|A — FastMCP Context integration]]

## Описание

Расширить `run_debate_loop(state, progress_callback=None)`. На каждый turn после успешной/неуспешной попытки — `await progress_callback(turn_idx + 1, max_turns, status_msg)`. Если callback None — поведение не меняется (backward compat).

## Acceptance Criteria

- [ ] `run_debate_loop` принимает optional `progress_callback: Callable[[int, int, str], Awaitable[None]] | None = None`
- [ ] После каждого turn: `if progress_callback: await progress_callback(turns_completed, max_turns, msg)`
- [ ] msg содержит: speaker name + succeeded/failed + duration_seconds
- [ ] Если callback raises — log warning + continue (не убиваем debate из-за UI)
- [ ] Backward compat: existing tests без callback продолжают проходить
- [ ] Bump pyproject `version = "0.8.0"`
- [ ] Unit test: запустить loop с mock callback → проверить что callback вызван N раз с правильными args

## Файлы

| Действие | Путь |
|----------|------|
| Изменить | src/consult_mcp/debate/loop.py |
| Изменить | pyproject.toml |
| Изменить | src/consult_mcp/__init__.py (__version__) |

## Проверка

1. `pytest tests/test_debate_loop.py` — все existing passed
2. Новый тест: `run_debate_loop(state, callback)` → callback called M times где M = turns_completed
3. Callback raises → log warning, debate всё равно завершается
