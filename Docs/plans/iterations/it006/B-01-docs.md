---
title: "B-01: README + CHANGELOG update for debate_export"
task_id: "B-01"
block: "B — Docs"
iteration: "IT-006"
status: done
priority: Should
assignee: "programmer"
depends_on: [A-01]
blocks: []
estimated_size: XS
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it006
  - docs
---

# B-01: README + CHANGELOG update for debate_export

> Блок: [[it006-markdown-export#Блок B Docs|B — Docs]]

## Описание

Добавить пример `debate_export` в README "Async debate" section. CHANGELOG entry для 0.6.0.

## Acceptance Criteria

- [ ] README "Async debate" раздел содержит пример `debate_export(debate_id, format="md")` с фрагментом expected output (truncated frontmatter + 1 turn)
- [ ] Tools count в overview обновлён (15 → 16)
- [ ] CHANGELOG entry `## [0.6.0]` с описанием нового tool

## Файлы

| Действие | Путь |
|----------|------|
| Изменить | README.md |
| Изменить | CHANGELOG.md |

## Проверка

1. README example выглядит корректно
2. Manual: скопировать пример в Claude Code, выполнить — output matches expectation
