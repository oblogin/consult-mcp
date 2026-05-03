---
title: "B-03: Detail page with rendered transcript"
task_id: "B-03"
block: "B — Web UI core"
iteration: "IT-009"
status: pending
priority: Must
assignee: "programmer"
depends_on: [B-02]
blocks: [C-01, D-01]
estimated_size: M
date_created: "2026-05-03"
date_completed: ""
tags:
  - it009
  - web
---

# B-03: Detail page with rendered transcript

> Блок: [[it009-web-ui#Блок B Web UI core|B — Web UI core]]

## Описание

`GET /debates/<id>` — full transcript view. Header с metadata, numbered turn cards. Markdown в response рендерится через `markdown` lib (новая dependency в `[web]` extras). Code blocks — syntax highlighting через Pygments (transitive dep markdown).

Lookup: memory first, fallback на archive (consistent с debate_status/replay).

## Acceptance Criteria

- [ ] Route `GET /debates/<id>` returns detail.html
- [ ] Lookup memory → archive → 404 если не найден
- [ ] Header section: id (small), state badge (colored), agents, topic (large), started_at/finished_at, terminated_by, turn_count
- [ ] Каждый turn — `<article>` с heading "Turn N — agent (took Xs)" + body (markdown rendered)
- [ ] Failed turns: red border + error message displayed
- [ ] "Export as markdown" link → calls `debate_export(id, format="md")` через тонкий internal endpoint, returns text/markdown
- [ ] Back link → `/`
- [ ] `markdown` + `pygments` добавлены в `[web]` deps

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/web/templates/detail.html |
| Изменить | src/consult_mcp/web/routes.py |
| Изменить | pyproject.toml ([web] extras) |

## Проверка

1. `GET /debates/<existing_id>` → renders transcript
2. Code blocks подсвечены
3. Failed turn виден с red styling
4. Unknown id → 404 page
5. "Export markdown" downloads .md file
