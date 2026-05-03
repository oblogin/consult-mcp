---
title: "D-01: Smoke tests"
task_id: "D-01"
block: "D — Tests & docs"
iteration: "IT-004"
status: done
priority: Must
assignee: "programmer"
depends_on: [A-02, B-02, C-01]
blocks: [D-02]
estimated_size: S
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it004
  - tests
---

# D-01: Smoke tests

> Блок: [[it004-niche-tools#Блок D Tests & docs|D — Tests & docs]]

## Описание

Smoke-тесты для 3 новых тулзов (как в IT-001/IT-002).

3 теста, все `@pytest.mark.smoke`:
1. `test_planner_real` — `planner(agent="claude", problem="Build a CLI todo app")` → status=success, plan.tasks содержит 3+ задач, parse_error=False (или хотя бы raw_response непустой)
2. `test_diff_review_with_text` — синтетический diff text → diff_review через gemini → status=success, какие-то findings
3. `test_apilookup_real` — `apilookup(query="What is the current year?")` → ответ содержит "2026" (актуальный год)

## Acceptance Criteria

- [x] Файл `tests/test_smoke_it004.py` содержит 3 теста из описания
- [x] Все помечены `@pytest.mark.smoke`
- [x] `test_diff_review_with_text` использует hardcoded diff string (не git) — не требует git
- [x] `test_planner_real` валидирует JSON parse если parse_ok, иначе принимает raw_response
- [x] `test_apilookup_real` принимает любую вариацию ответа с "2026" в тексте
- [x] `pytest -m smoke -v` (с CLI) — все 3 passed

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | tests/test_smoke_it004.py |

## Проверка

1. `pytest tests/test_smoke_it004.py -m smoke -v` — все 3 passed (с CLI)
2. На машине без gemini → apilookup test SKIPPED, остальные пробуют другие agents (claude/codex)
