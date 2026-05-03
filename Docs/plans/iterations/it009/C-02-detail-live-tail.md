---
title: "C-02: Detail page consumes SSE for live tail"
task_id: "C-02"
block: "C — Web live tail"
iteration: "IT-009"
status: pending
priority: Must
assignee: "programmer"
depends_on: [C-01]
blocks: [D-01]
estimated_size: S
date_created: "2026-05-03"
date_completed: ""
tags:
  - it009
  - web
  - sse
---

# C-02: Detail page consumes SSE for live tail

> Блок: [[it009-web-ui#Блок C Web live tail|C — Web live tail]]

## Описание

В `detail.html` добавить минимальный JS (без фреймворка) который для running debate подключается к SSE endpoint и appends new turns в DOM как они приходят. Когда event "completed" — disconnect и обновляет state badge.

## Acceptance Criteria

- [ ] `detail.html` содержит inline JS (≤ 50 строк) — `EventSource` connection к `/debates/<id>/stream` если state=running
- [ ] При `event: turn` — appends new `<article>` в transcript section
- [ ] При `event: completed` — обновляет header state badge, закрывает SSE
- [ ] Если state=completed/error/cancelled при initial render — JS не подключается
- [ ] Visual indicator (например, pulse animation) пока live tail активен
- [ ] Manual test: открыть detail page running debate → видны новые turns без F5

## Файлы

| Действие | Путь |
|----------|------|
| Изменить | src/consult_mcp/web/templates/detail.html |

## Проверка

1. Open running debate в browser → live updates видны
2. После окончания debate — UI обновляет badge, новые turns не приходят
3. Open completed debate → JS не подключается (no EventSource init)
