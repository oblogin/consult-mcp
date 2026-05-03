---
title: "D-01: debate_start tool"
task_id: "D-01"
block: "D — Debate tools"
iteration: "IT-003"
status: done
priority: Must
assignee: "programmer"
depends_on: [C-01, E-01]
blocks: [G-01]
estimated_size: M
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it003
  - mcp
---

# D-01: debate_start tool

> Блок: [[it003-debate-async#Блок D Debate tools|D — Debate tools]]

## Описание

Главный entry-point для async debate. Возвращает `debate_id` мгновенно, спавнит loop в фоне.

Подпись:
```python
@mcp.tool()
async def debate_start(
    agents: list[str],
    topic: str,
    max_turns: int = 10,
    history_window: int = 6,
    persona: str = "default",
    terminator: str | dict = "any",
    timeout_seconds_per_turn: float = 120.0,
) -> dict:
    """Start an async round-robin debate. Returns debate_id immediately."""
```

Workflow:
1. Валидация: `agents` 2-6 элементов, все известны registry; `max_turns` 2-20; `history_window` 2-20
2. `parse_terminator(terminator)` — на ValueError возвращаем error
3. Создаём `DebateState` с уникальным `id = uuid4().hex`
4. `cancel_snapshot = CancellationRegistry.get().snapshot(id)` (= 0 для нового id)
5. `state.cancel_generation_at_start = cancel_snapshot`
6. `task = asyncio.create_task(run_debate_loop(state))` — спавним loop
7. `state.task_handle = task`
8. `await DebateStore.get().add(state)`
9. Return `{debate_id: id, started_at: ..., agents, topic, max_turns, terminator: terminator_repr}`

## Acceptance Criteria

- [x] Файл `src/consult_mcp/tools/debate_start.py` содержит `@mcp.tool()` функцию `debate_start`
- [x] Сигнатура соответствует описанию
- [x] Валидация: `len(agents) < 2` или `> 6` → error type=invalid_agents_count
- [x] Любой agent не в registry → error type=unknown_agent (с указанием какого)
- [x] `max_turns` вне [2,20] → error type=invalid_max_turns
- [x] `history_window` вне [2,20] → error type=invalid_history_window
- [x] Active debates count >= `MAX_ACTIVE_DEBATES` (default 5, env `CONSULT_MCP_MAX_ACTIVE_DEBATES`) → error type=resource_limit, message с указанием активных IDs
- [x] Невалидный terminator spec → error type=invalid_terminator с message от parse_terminator
- [x] Возвращает success dict БЫСТРО (< 100 ms)
- [x] `DebateStore.get().get_by_id(id)` сразу после возврата — возвращает state с `state="pending"` или `"running"`
- [x] Логирование: `"debate_start: id={id} agents={X} max_turns={N} terminator={T}"`

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/tools/debate_start.py |
| Изменить | src/consult_mcp/tools/__init__.py |

## Проверка

1. `tools/list` → запись debate_start
2. Real call с валидными параметрами → возвращает `debate_id` за < 1 сек
3. Сразу `debate_status(id)` → state="pending" или "running" с пустым/частичным transcript
4. Через несколько минут → state="completed", transcript заполнен
5. `debate_start(agents=["x"])` → error invalid_agents_count
