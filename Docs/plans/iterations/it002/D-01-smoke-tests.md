---
title: "D-01: Smoke tests for new tools"
task_id: "D-01"
block: "D — Tests & docs"
iteration: "IT-002"
status: done
priority: Must
assignee: "programmer"
depends_on: [A-02, A-03, B-01, B-02, C-02, C-03]
blocks: [D-02]
estimated_size: S
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it002
  - tests
---

# D-01: Smoke tests for new tools

> Блок: [[it002-specialized-tools#Блок D Tests & docs|D — Tests & docs]]

## Описание

Smoke-тесты против реальных CLI для всех 4 новых тулзов (как E-01 в IT-001). Используем тот же `@pytest.mark.smoke` marker и `cli_available` fixture.

5 тестов:
1. `test_codereview_real_files` — codereview на одном tiny файле против gemini, проверяем status=success и наличие хотя бы одной finding (или raw response)
2. `test_consensus_with_stances` — consensus с 2 агентами и 2 stances ("for","against"), проверяем что в каждом ответе есть характерные слова (against содержит "however"/"risk"/etc., for содержит "benefit"/"advantage")
3. `test_challenge_pushback` — challenge на тривиальный claim, проверяем status=success и что ответ не пустой
4. `test_implement_creates_file` — создаём `tempfile`-based git репо, запускаем implement(codex, "create file hello.txt with content 'hi'"), проверяем что hello.txt создан и diff содержит его
5. `test_diff_capture_isolated` — unit-style тест на `GitDiffCapture` без real CLI

Тест implement — самый медленный (60-180 секунд), помечаем `@pytest.mark.slow`.

## Acceptance Criteria

- [x] Файл `tests/test_smoke_it002.py` содержит 5 тестов из описания
- [x] Все CLI-зависимые помечены `@pytest.mark.smoke`
- [x] `test_implement_creates_file` дополнительно `@pytest.mark.slow`
- [x] `pyproject.toml` обновлён — markers `smoke` и `slow` зарегистрированы
- [x] Команда `pytest -m smoke -v` (с CLI) — все 5 passed
- [x] Команда `pytest -m "smoke and not slow"` — 4 passed (implement skipped)
- [x] `test_implement_creates_file` использует `tempfile.TemporaryDirectory()` + `subprocess.run(["git","init"])` для setup, cleanup автоматический
- [x] Если в среде нет git → implement test skipped с понятным message

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | tests/test_smoke_it002.py |
| Изменить | pyproject.toml (markers) |

## Проверка

1. `pytest -m smoke -v tests/test_smoke_it002.py` — все passed (с установленными CLI и git)
2. На машине без git → implement test SKIPPED, остальные passed
3. Запуск через `pytest -m "not slow"` — implement test пропущен
