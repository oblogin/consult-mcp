---
title: "A-02: TUI list view + filters"
task_id: "A-02"
block: "A — TUI viewer"
iteration: "IT-009"
status: pending
priority: Must
assignee: "programmer"
depends_on: [A-01]
blocks: [A-03, D-01]
estimated_size: M
date_created: "2026-05-03"
date_completed: ""
tags:
  - it009
  - tui
---

# A-02: TUI list view + filters

> Блок: [[it009-web-ui#Блок A TUI viewer|A — TUI viewer]]

## Описание

Главный TUI экран — список debates из архива (через `archive_list`). Используем `rich.table.Table` для рендеринга. Keyboard navigation: ↑↓ — выбор row, Enter — открывает detail (A-03), Q — выход, F — открывает filter dialog.

Filters: by date range (last 24h / 7d / all), by agent (multi-select), by state (completed/cancelled/error/all). Filter state в-memory — не сохраняется между запусками.

## Acceptance Criteria

- [ ] `src/consult_mcp/ui/list_view.py` содержит `ListView` class с методами `render(filters) -> Table` и `next/prev/select`
- [ ] Использует `archive_list(limit=100)` для базового набора
- [ ] Применяет filters in-memory (date range, agents, state)
- [ ] Колонки таблицы: started_at | state | agents | topic (truncated to 60 chars) | turn_count
- [ ] Selected row подсвечивается через `rich` Style
- [ ] ↑↓ перемещает selection, Enter возвращает selected debate_id (вызывающему — A-03)
- [ ] F (filters) открывает dialog с radio buttons (rich Live) → возвращает new filters
- [ ] Q возвращает None (выход)
- [ ] Empty archive → "No debates yet — start one with debate_start MCP tool" message
- [ ] Unit test: filters применяются корректно (mock archive)

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/ui/list_view.py |
| Изменить | src/consult_mcp/ui/app.py (wire to list view) |

## Проверка

1. `consult-mcp tui` показывает архив (если есть debates), пустой если нет
2. ↑↓ навигация работает
3. F → filter dialog → applied → list refreshed
4. Q закрывает приложение чисто
