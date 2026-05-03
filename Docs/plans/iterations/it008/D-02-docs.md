---
title: "D-02: README + CHANGELOG for streaming"
task_id: "D-02"
block: "D — Tests & docs"
iteration: "IT-008"
status: done
priority: Should
assignee: "programmer"
depends_on: [D-01]
blocks: []
estimated_size: S
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it008
  - docs
---

# D-02: README + CHANGELOG for streaming

> Блок: [[it008-streaming#Блок D Tests & docs|D — Tests & docs]]

## Описание

В README "Async debate" раздел добавить подсекцию "Live progress (streaming variant)" с примером `debate_run`. Объяснить когда использовать `debate_start` vs `debate_run`. CHANGELOG entry для 0.8.0.

## Acceptance Criteria

- [ ] README "Async debate" section получает новую подсекцию о `debate_run` со example
- [ ] README таблица "When to use vs council" обновлена (или создаётся новая "debate_start vs debate_run")
- [ ] Tools count в overview обновлён (16 → 17)
- [ ] CHANGELOG entry `## [0.8.0]` со списком: debate_run tool, council progress hooks, loop progress_callback param

## Файлы

| Действие | Путь |
|----------|------|
| Изменить | README.md |
| Изменить | CHANGELOG.md |

## Проверка

1. Manual review README на github.com — все sections рендерятся
2. CHANGELOG markdownlint passes
