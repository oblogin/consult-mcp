---
title: "A-03: TUI transcript detail + live tail"
task_id: "A-03"
block: "A — TUI viewer"
iteration: "IT-009"
status: pending
priority: Must
assignee: "programmer"
depends_on: [A-02]
blocks: [D-01]
estimated_size: M
date_created: "2026-05-03"
date_completed: ""
tags:
  - it009
  - tui
---

# A-03: TUI transcript detail + live tail

> Блок: [[it009-web-ui#Блок A TUI viewer|A — TUI viewer]]

## Описание

Detail screen — после выбора debate из A-02. Рендерит full transcript: header с metadata + numbered turns с agent badges. Скролл через PgUp/PgDn. ESC возвращает в list view.

Если debate в state="running" — включён "live tail" mode: каждые 2 секунды re-load state из DebateStore (не archive — running ещё не в архиве), append новые turns в конец view.

## Acceptance Criteria

- [ ] `src/consult_mcp/ui/detail_view.py` содержит `DetailView` class
- [ ] Header: debate_id, agents, started_at, state, terminated_by, turn_count
- [ ] Каждый turn в отдельной "карточке" с rich.panel: title=`Turn N — agent (took Xs)`, body=response
- [ ] Failed turns с red panel border + error message внизу
- [ ] PgUp/PgDn скроллит, Home/End — в начало/конец, ESC возвращает в A-02
- [ ] Если state="running": polling раз в 2 секунды через `DebateStore.get().get_by_id()`, новые turns появляются inline
- [ ] Polling останавливается когда state переходит в финальный
- [ ] Unit test: render с completed debate → expected output structure

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/ui/detail_view.py |
| Изменить | src/consult_mcp/ui/app.py |

## Проверка

1. Open completed debate → виден full transcript, статичный
2. Open running debate → polling работает, новые turns appear within 2s
3. ESC возвращает в list view (state restored)
4. Огромный debate (50+ turns) — scrolling smooth
