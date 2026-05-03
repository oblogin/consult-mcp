---
title: "B-01: debate_run streaming tool"
task_id: "B-01"
block: "B — Streaming variants"
iteration: "IT-008"
status: done
priority: Must
assignee: "programmer"
depends_on: [A-02]
blocks: [C-01, D-01]
estimated_size: M
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it008
  - streaming
---

# B-01: debate_run streaming tool

> Блок: [[it008-streaming#Блок B Streaming variants|B — Streaming variants]]

## Описание

`debate_run(...)` — long-running tool который возвращается КОГДА debate завершился, с прогрессом по пути. Внутренне: создаёт state как `debate_start`, spawn'ит loop с `progress_callback = make_progress_callback(ctx)`, **await'ит** task до окончания, возвращает финальный transcript (как debate_status вернул бы).

Ключевое отличие от `debate_start`: блокирует caller на длительность debate'а. Для use case "хочу видеть live progress в чате".

## Acceptance Criteria

- [ ] Файл `src/consult_mcp/tools/debate_run.py` содержит `@mcp.tool()` функцию `debate_run`
- [ ] Сигнатура matches `debate_start` + дополнительный `ctx: Context` параметр (FastMCP инжектит автоматически)
- [ ] Та же валидация что у debate_start (agents, max_turns, terminator, resource_limit)
- [ ] Создаёт DebateState через ту же логику что debate_start
- [ ] `progress_callback = make_progress_callback(ctx)` передаётся в run_debate_loop
- [ ] Tool **await**'ит окончания debate (в отличие от debate_start который spawns + returns)
- [ ] Returns full transcript при finalize — same shape как debate_status response
- [ ] Регистрация в `tools/__init__.py`
- [ ] Unit tests: mock ctx → verify progress reports per turn + final state

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/tools/debate_run.py |
| Изменить | src/consult_mcp/tools/__init__.py |

## Проверка

1. `tools/list` → запись `debate_run`
2. Mock test: `debate_run(...)` блокирует до окончания, mock ctx получает N progress events (N = turns)
3. Resource limit работает (как у debate_start)
4. Real test (через real CLIs): прогресс events видны в Claude Code UI
