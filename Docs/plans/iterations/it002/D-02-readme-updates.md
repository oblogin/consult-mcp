---
title: "D-02: README updates"
task_id: "D-02"
block: "D — Tests & docs"
iteration: "IT-002"
status: done
priority: Should
assignee: "programmer"
depends_on: [D-01]
blocks: []
estimated_size: S
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it002
  - docs
---

# D-02: README updates

> Блок: [[it002-specialized-tools#Блок D Tests & docs|D — Tests & docs]]

## Описание

Расширение README.md новыми секциями: примеры использования 4 новых тулзов, обновление списка персон (добавлен skeptic), обновление version в badge/header.

Также `CHANGELOG.md` (создаётся в этой задаче если не существует) — entry для 0.2.0 с changelog в формате Keep a Changelog.

Секции README после обновления:
- В **Quick start**: добавить пример `codereview` (cross-validation use case)
- Новый раздел **Specialized tools** с примерами `consensus`, `challenge`, `implement`
- В **Personas**: skeptic с описанием
- В **Roadmap**: вычеркнуть IT-002 как done, оставить IT-003/IT-004 как next

## Acceptance Criteria

- [x] README раздел "Quick start" содержит пример `codereview` с реальным выводом
- [x] Новый раздел "Specialized tools" описывает все 4 (codereview, consensus, challenge, implement) с 1 примером каждого
- [x] Раздел "Personas" обновлён — теперь 6 personas включая skeptic
- [x] Раздел "Roadmap" обновлён — IT-001 и IT-002 done, IT-003/IT-004 next
- [x] `CHANGELOG.md` существует с entry для `## [0.2.0] - 2026-XX-XX`
- [x] CHANGELOG entry содержит секции `Added` (4 новых тула + skeptic persona) и `Changed` (`BaseCLIAgent` теперь поддерживает mutation_args + cwd)
- [x] Все code blocks в README проходят manual review — синтаксис правильный, ожидаемый output реалистичный

## Файлы

| Действие | Путь |
|----------|------|
| Изменить | README.md |
| Создать  | CHANGELOG.md |

## Проверка

1. Manual review README на GitHub — все секции отображаются, code blocks правильно подсвечены
2. Скопировать пример `codereview` в свежий test проект — работает
3. CHANGELOG проходит linter (markdownlint) без ошибок
