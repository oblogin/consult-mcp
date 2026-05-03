---
title: "G-02: README + CHANGELOG"
task_id: "G-02"
block: "G — Tests & docs"
iteration: "IT-003"
status: done
priority: Should
assignee: "programmer"
depends_on: [G-01]
blocks: []
estimated_size: S
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it003
  - docs
---

# G-02: README + CHANGELOG

> Блок: [[it003-debate-async#Блок G Tests & docs|G — Tests & docs]]

## Описание

Большой раздел в README про async debate + council. Это самая сложная часть проекта — нужны хорошие примеры, объяснения когда что использовать.

Структура нового раздела README "Async Debate":
1. **When to use vs council** — таблица: short answer (council 3-stage) vs long deliberation (debate)
2. **Quick example debate** — `debate_start` → poll `debate_status` → final transcript
3. **Terminator semantics** — пресеты + JSON примеры
4. **Cancellation** — как и когда использовать
5. **Archive & replay** — где хранится, как извлечь старый
6. **Limitations** — single-process, restart loses active debates, etc.

Раздел "Council":
- Pattern (Stage 1 → 2 → 3) с диаграммой
- Real example output truncated

CHANGELOG entry для 0.3.0: Added (debate_*, council, archive), Changed (DebateState, server lifecycle).

## Acceptance Criteria

- [x] README содержит новый раздел "Async Debate" с 6 пунктами из описания
- [x] README содержит раздел "Council" с пояснением 3-stage pattern
- [x] Примеры в этих разделах — реальные (real CLI output, truncated если нужно)
- [x] Раздел "Limitations" честно перечисляет ограничения (single-process, no restart resilience, single-machine)
- [x] Roadmap обновлён — IT-003 done, IT-004 next
- [x] CHANGELOG entry для `## [0.3.0]` с Added и Changed секциями
- [x] Все code blocks в README pass syntax check

## Файлы

| Действие | Путь |
|----------|------|
| Изменить | README.md |
| Изменить | CHANGELOG.md |

## Проверка

1. Manual review README на GitHub
2. Кто-то впервые читающий — сможет понять разницу council vs debate за < 2 минуты
3. CHANGELOG проходит markdownlint
