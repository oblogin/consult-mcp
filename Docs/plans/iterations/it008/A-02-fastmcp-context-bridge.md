---
title: "A-02: FastMCP Context bridge helper"
task_id: "A-02"
block: "A — FastMCP Context integration"
iteration: "IT-008"
status: done
priority: Must
assignee: "programmer"
depends_on: [A-01]
blocks: [B-01, B-02]
estimated_size: S
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it008
  - streaming
---

# A-02: FastMCP Context bridge helper

> Блок: [[it008-streaming#Блок A FastMCP Context integration|A — FastMCP Context integration]]

## Описание

`tools/_streaming.py` с функцией `make_progress_callback(ctx)` — принимает FastMCP `Context`, возвращает async callable пригодный для loop's `progress_callback` параметра. Внутри: `await ctx.report_progress(progress=current, total=total)` + `await ctx.info(msg)`.

Helper enables clean separation: loop ничего не знает про MCP, tools.streaming делает мост.

## Acceptance Criteria

- [ ] Файл `src/consult_mcp/tools/_streaming.py` содержит `make_progress_callback(ctx) -> Callable[[int, int, str], Awaitable[None]]`
- [ ] Возвращённый callback: `await ctx.report_progress(current, total)` + `await ctx.info(msg)` если ctx не None
- [ ] Если ctx None — callback noop (для testing/non-streaming path)
- [ ] Unit test: mock Context → проверить что report_progress + info вызваны с ожидаемыми args

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/tools/_streaming.py |
| Создать  | tests/test_streaming_bridge.py |

## Проверка

1. `pytest tests/test_streaming_bridge.py` passed
2. Type-check: `mypy src/consult_mcp/tools/_streaming.py` без errors
