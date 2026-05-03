---
title: "B-02: List page (filters, pagination)"
task_id: "B-02"
block: "B — Web UI core"
iteration: "IT-009"
status: pending
priority: Must
assignee: "programmer"
depends_on: [B-01]
blocks: [B-03, C-01]
estimated_size: S
date_created: "2026-05-03"
date_completed: ""
tags:
  - it009
  - web
---

# B-02: List page (filters, pagination)

> Блок: [[it009-web-ui#Блок B Web UI core|B — Web UI core]]

## Описание

`GET /` — list page с архивом debates. Filters через query params: `?date=last7d&agent=claude&state=completed&page=1`. Pagination: 20 per page. Server-side rendered Jinja2 template, минимум JS.

## Acceptance Criteria

- [ ] Route `GET /` returns rendered list.html template
- [ ] Query params parsed: `date` (last24h/last7d/all/custom), `agent` (multi-select), `state` (completed/cancelled/error/all), `page` (int, default 1)
- [ ] `archive_list(limit=100)` + filter в-memory (для MVP — no SQLite-side filtering)
- [ ] Pagination: 20 rows per page, prev/next links
- [ ] Каждая row кликабельна → ведёт на `/debates/<id>`
- [ ] Filter form вверху страницы submit'ит как GET с query params
- [ ] Empty state с подсказкой
- [ ] CSS — простой inline или single static.css

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/web/routes.py |
| Создать  | src/consult_mcp/web/templates/base.html |
| Создать  | src/consult_mcp/web/templates/list.html |
| Изменить | src/consult_mcp/web/app.py (mount routes) |

## Проверка

1. `GET /` → список debates с filter form
2. `?state=completed` → filter работает
3. `?page=2` — следующие 20
4. Empty archive → empty state visible
