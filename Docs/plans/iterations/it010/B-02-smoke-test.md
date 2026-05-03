---
title: "B-02: Smoke test (реальные CLI на маленьком task)"
task_id: "B-02"
block: "B — Tests & docs"
iteration: "IT-010"
status: done
priority: Should
assignee: "programmer"
depends_on: [A-02]
blocks: [B-03]
estimated_size: S
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it010
  - smoke
---

# B-02: Smoke test реальной цепочки

> Блок: [[it010-delegate-implementation#Блок B Tests docs|B — Tests & docs]]

> **Версия 1.1 (2026-05-03):** добавлены explicit timeout overrides + outer wait_for + slow mark после ревью совета (claude #6). Real-CLI smoke не блокирует PR gate.

## Описание

End-to-end smoke test — запускает `delegate_implementation` против реальных CLI (claude/codex/gemini) на тривиальном task в одноразовом temp git-репозитории. Проверяет, что цепочка не падает на boilerplate-уровне (валидация аргументов, рендер плана, mutation activate, diff capture, parallel fan-out reviewers).

**Не PR gate.** Помечается `@pytest.mark.smoke` и `@pytest.mark.slow` — запускается только вручную или в nightly job. Production timeout dpefaults НЕ применяются — smoke override.

Test task: «Создай файл `hello.py` с функцией `def hello(name): return f"Hello, {name}!"` и юнит-тест к ней». Простейшая задача, должна укладываться в ≤ 5 минут implement-стадии.

## Acceptance Criteria

- [ ] `tests/test_smoke_delegate_implementation.py` создан, marks `smoke` и `slow`
- [ ] Skip если `claude`/`codex`/`gemini` бинарей нет в PATH (skipif с reason)
- [ ] Создаётся temp git-репозиторий через `tmp_path` + `git init`
- [ ] Устанавливается env `CONSULT_MCP_ALLOWED_BASE=<tmp_path>`
- [ ] Вызов `delegate_implementation(task="...", base_path=<tmp_path>)` с **explicit timeout overrides**:
  - `plan_timeout=60.0`
  - `implement_timeout=300.0` (НЕ default 1800 — smoke не должен висеть 30 минут)
  - `review_timeout=60.0`
- [ ] **Outer wait_for:** весь `delegate_implementation` обёрнут в `asyncio.wait_for(..., timeout=720)` (12 мин hard limit)
- [ ] Lenient assertions (по примеру существующих smoke):
  - `result["status"]` ∈ {"success", "partial_success", "partial_error"} — НЕ требуем strict success (CLI может flaky)
  - `result["plan"]["status"] == "success"` ИЛИ `parse_error == True` (plan этап должен пройти)
  - Если `result["status"] == "success"` — `len(result["implementation"]["files_created"]) >= 1`
  - `metadata.duration_seconds_per_stage` содержит все три ключа `plan`, `implement`, `review`
- [ ] Полный test ≤ 12 минут wall-clock с реальными CLI
- [ ] `pytest -m smoke -v -k delegate` запускает только этот тест
- [ ] CI workflow: запускается в nightly job, **не блокирует PR**. Документировано в README

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | tests/test_smoke_delegate_implementation.py |

## Проверка

1. `pytest -m smoke tests/test_smoke_delegate_implementation.py -v` (с авторизованными CLI) → passed или explicit failure_reason
2. Тот же тест без CLI → skipped, не failed
3. PR build: `pytest -m "not smoke and not slow" -q` — этот test НЕ запущен
