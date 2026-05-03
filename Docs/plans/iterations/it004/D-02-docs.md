---
title: "D-02: README + CHANGELOG"
task_id: "D-02"
block: "D — Tests & docs"
iteration: "IT-004"
status: done
priority: Should
assignee: "programmer"
depends_on: [D-01]
blocks: []
estimated_size: S
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it004
  - docs
---

# D-02: README + CHANGELOG

> Блок: [[it004-niche-tools#Блок D Tests & docs|D — Tests & docs]]

## Описание

Финальные обновления документации. Этот тул — если выполнен IT-001..IT-004 — закрывает MVP roadmap.

Структура README обновлений:
- Раздел "Specialized tools": добавить `planner`, `diff_review`, `apilookup`
- Personas список: 8 теперь (default, architect, reviewer, researcher, coder, skeptic, planner, researcher_current)
- Roadmap: вычеркнуть IT-004; новый раздел "What's next" с предложениями: web UI, streaming, community personas, **docs site** (Sphinx/MkDocs если README превышает 800 строк или появляется > 15 tools)

CHANGELOG entry для 0.4.0: Added (3 tools + 2 personas).

## Acceptance Criteria

- [x] README раздел "Specialized tools" содержит примеры всех 3 новых
- [x] README "Personas" список — 8 персон с описаниями
- [x] README "Roadmap" — IT-001..IT-004 done, "What's next" список
- [x] CHANGELOG entry для `## [0.4.0]` с Added: planner, diff_review, apilookup, planner persona, researcher_current persona
- [x] Все code blocks pass syntax check
- [x] README < 500 строк (если больше — вынести разделы в `docs/`)

## Файлы

| Действие | Путь |
|----------|------|
| Изменить | README.md |
| Изменить | CHANGELOG.md |

## Проверка

1. Manual review README на GitHub — все 4 итерации представлены, нет dangling references
2. CHANGELOG markdownlint passes
3. Скопировать README на чистого друга → они могут поставить и попробовать без вопросов
