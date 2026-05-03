---
title: "D-02: README + CHANGELOG for Web UI"
task_id: "D-02"
block: "D — Tests & docs"
iteration: "IT-009"
status: pending
priority: Should
assignee: "programmer"
depends_on: [D-01]
blocks: []
estimated_size: S
date_created: "2026-05-03"
date_completed: ""
tags:
  - it009
  - docs
---

# D-02: README + CHANGELOG for Web UI

> Блок: [[it009-web-ui#Блок D Tests & docs|D — Tests & docs]]

## Описание

Новый раздел в README "Optional UIs" описывающий TUI и Web с install instructions и screenshots/ASCII art. CHANGELOG entry для 0.9.0.

## Acceptance Criteria

- [ ] README раздел "Optional UIs" содержит:
  - Описание TUI (одна команда + key bindings)
  - Описание Web UI (start command + URL + token security note)
  - Install snippets `pip install consult-mcp[tui]` и `[web]`
  - Note что они опциональные — default install не требует
- [ ] Roadmap раздел обновлён — IT-006..IT-009 done (если все прошли), Or показывает что IT-009 теперь shipped
- [ ] CHANGELOG entry `## [0.9.0]` со списком: `consult-mcp tui`, `consult-mcp web`, optional deps `[tui]`/`[web]`, SSE live tail

## Файлы

| Действие | Путь |
|----------|------|
| Изменить | README.md |
| Изменить | CHANGELOG.md |

## Проверка

1. README рендерится на github.com
2. CHANGELOG markdownlint passes
3. Manual: новичок читает README → знает что UI опциональный, как установить, какие keys работают в TUI
