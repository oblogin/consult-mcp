---
title: "D-01: Unit + smoke tests with mocked Context"
task_id: "D-01"
block: "D — Tests & docs"
iteration: "IT-008"
status: done
priority: Must
assignee: "programmer"
depends_on: [B-01, B-02, C-01]
blocks: [D-02]
estimated_size: M
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it008
  - tests
---

# D-01: Unit + smoke tests with mocked Context

> Блок: [[it008-streaming#Блок D Tests & docs|D — Tests & docs]]

## Описание

Сводный тест-файл `test_streaming.py` с mock Context фикстурой и 6+ тестами. Smoke в `test_smoke_it008.py` — реальный `debate_run` против CLI с проверкой что МСР progress notifications можно видеть в stderr/log.

## Acceptance Criteria

- [ ] Файл `tests/test_streaming.py`:
  - test debate_run happy path с mock ctx (3+ progress events received)
  - test debate_run cancel mid-stream (status="cancelled")
  - test debate_run agent failure (status="error" + partial transcript)
  - test council progress (3 events)
  - test loop progress_callback called per turn
  - test progress_callback raises → log warning, debate completes
- [ ] Файл `tests/test_smoke_it008.py` (`@pytest.mark.smoke @pytest.mark.slow`):
  - real `debate_run` 2-turn debate, проверка что result.status in (success, partial, cancelled)
- [ ] Все non-smoke тесты passed: `pytest -m "not smoke" -q`

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | tests/test_streaming.py |
| Создать  | tests/test_smoke_it008.py |

## Проверка

1. `pytest tests/test_streaming.py -v` — 6+ tests passed
2. `pytest -m smoke tests/test_smoke_it008.py` (если CLIs есть) — passed
3. `pytest -m "not smoke"` — entire suite passed (no regressions)
