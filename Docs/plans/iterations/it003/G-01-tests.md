---
title: "G-01: Integration tests"
task_id: "G-01"
block: "G — Tests & docs"
iteration: "IT-003"
status: done
priority: Must
assignee: "programmer"
depends_on: [D-01, D-02, D-03, D-04, F-01]
blocks: [G-02]
estimated_size: M
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it003
  - tests
---

# G-01: Integration tests

> Блок: [[it003-debate-async#Блок G Tests & docs|G — Tests & docs]]

## Описание

Тесты для async pipeline. Часть unit (mock agents через monkeypatch `_AGENTS`), часть smoke (real CLI).

Unit (без real CLI, через mock):
1. `test_debate_completes_max_turns` — 3 mock agents, max_turns=3 → state=completed, terminated_by=max_turns
2. `test_debate_done_marker` — mock agent возвращает "...DONE" на turn 2 → terminated_by=done
3. `test_debate_external_cancel` — start, через 0.1 sec cancel → eventual state=cancelled
4. `test_debate_all_slots_down` — все mock agents raise CLIAgentError → state=error, terminated_by=all_slots_down
5. `test_archive_persistence` — completed debate → restart store → debate_replay восстанавливает
6. `test_terminator_or_preset` — Terminator preset "any" работает (DONE OR max_turns)
7. `test_history_truncation` — debate с 10 turns → построенный prompt содержит turn 1 + последние 7 + omitted маркер
8. `test_council_3_stages` — mocked agents → stage1/2/3 все вызваны корректно

Smoke (real CLI, `@pytest.mark.smoke`, `@pytest.mark.slow`):
1. `test_debate_real_short` — real `debate_start(["claude","gemini"], topic, max_turns=2)` → завершается в нормальное время с реальными ответами
2. `test_council_real` — real `council(["claude","codex","gemini"], question)` → 3 stages в реальном времени

## Acceptance Criteria

- [x] Файл `tests/test_debate.py` содержит 8 unit тестов из описания
- [x] Файл `tests/test_smoke_it003.py` содержит 2 smoke теста
- [x] Unit тесты работают БЕЗ установленных CLI (monkeypatch `_AGENTS.get(name).run` через `unittest.mock.AsyncMock`)
- [x] Smoke тесты `@pytest.mark.smoke` + `@pytest.mark.slow` (debate medium, council long)
- [x] `pytest tests/test_debate.py -v` — все 8 passed
- [x] `pytest -m "smoke and not slow"` — пропускает все it003 smoke (потому что они slow)
- [x] `pytest -m "smoke and slow" -v` — debate_real_short < 5 min, council_real < 15 min

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | tests/test_debate.py |
| Создать  | tests/test_smoke_it003.py |

## Проверка

1. `pytest tests/test_debate.py -v` — все 8 unit passed
2. `pytest -m "smoke and slow" -v tests/test_smoke_it003.py` — 2 smoke passed (с CLI)
3. Coverage: основные пути (max_turns, done, cancel, all_slots_down) все покрыты
