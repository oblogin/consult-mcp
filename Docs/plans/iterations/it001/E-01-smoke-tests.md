---
title: "E-01: Smoke tests against real CLIs"
task_id: "E-01"
block: "E — Distribution & smoke"
iteration: "IT-001"
status: done
priority: Must
assignee: "programmer"
depends_on: [D-02, D-03]
blocks: [E-02]
estimated_size: S
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it001
  - tests
---

# E-01: Smoke tests against real CLIs

> Блок: [[it001-mvp-consult#Блок E Distribution & smoke|E — Distribution & smoke]]

## Описание

Минимальный набор интеграционных тестов которые гоняются против **реальных** установленных CLI (claude, codex, gemini). Цель — поймать regression'ы в флагах CLI или контрактах ответов. Не unit-тесты — это smoke слой над всем стеком.

Используем `pytest-asyncio` (добавляем в `[project.optional-dependencies] dev`). Тесты помечены `@pytest.mark.smoke` и `@pytest.mark.skipif(not cli_available, reason="CLI not in PATH")`. Запуск отдельной командой `pytest -m smoke -v`, чтобы CI/обычный test run не падал на машинах без всех CLI.

Минимальный набор (3 теста):
1. `test_consult_each_agent` — три вызова `consult` с тривиальным prompt'ом (например "What is 2+2? Answer with just the digit."). Каждый возвращает `status="success"` с непустым `response`.
2. `test_consult_parallel_all_agents` — один вызов `consult_parallel(["claude","codex","gemini"], ...)`, проверяем что `summary.succeeded == 3` или (для real life) хотя бы один success.
3. `test_persona_injection` — `consult(agent="claude", prompt="What's your role?", persona="architect")` — ответ содержит слова из system prompt persona "architect" (architecture, design, trade-offs — fuzzy match).

Также один **unit** тест без CLI: `test_unknown_agent_returns_error` — нет real CLI, проверяем error path для unknown agent name.

## Acceptance Criteria

- [x] Файл `tests/test_smoke.py` существует с тремя тестами помеченными `@pytest.mark.smoke`
- [x] Файл `tests/conftest.py` содержит fixture `cli_available(name)` который возвращает True/False через `shutil.which`
- [x] Каждый smoke-тест skip'ается если соответствующего CLI нет в PATH (через `pytest.mark.skipif`)
- [x] `tests/test_unit.py` (или `test_smoke.py`) содержит хотя бы один не-smoke тест который покрывает error path
- [x] `pyproject.toml` имеет `[project.optional-dependencies]` с `dev = ["pytest", "pytest-asyncio"]`
- [x] `pyproject.toml` имеет `[tool.pytest.ini_options]` с `markers = ["smoke: real CLI smoke tests"]` и `asyncio_mode = "auto"`
- [x] Команда `pytest -m smoke -v` (с установленными CLI) — все три теста passed
- [x] Команда `pytest -m "not smoke"` — passes без real CLI (для CI)

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | tests/__init__.py |
| Создать  | tests/conftest.py |
| Создать  | tests/test_smoke.py |
| Изменить | pyproject.toml |

## Проверка

1. `pip install -e ".[dev]"` — устанавливает pytest и pytest-asyncio
2. `pytest -m smoke -v` — три теста passed (если все 3 CLI установлены), либо skip с понятным сообщением
3. `pytest -m "not smoke" -v` — non-smoke тесты passed, smoke skipped по marker
4. Удалить из PATH (временно) `gemini` → `pytest -m smoke -v` показывает gemini тест как SKIPPED, остальные продолжают
