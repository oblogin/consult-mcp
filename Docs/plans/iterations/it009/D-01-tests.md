---
title: "D-01: Unit + smoke tests for TUI + Web UI"
task_id: "D-01"
block: "D — Tests & docs"
iteration: "IT-009"
status: pending
priority: Must
assignee: "programmer"
depends_on: [A-03, C-02]
blocks: [D-02]
estimated_size: M
date_created: "2026-05-03"
date_completed: ""
tags:
  - it009
  - tests
---

# D-01: Unit + smoke tests for TUI + Web UI

> Блок: [[it009-web-ui#Блок D Tests & docs|D — Tests & docs]]

## Описание

Тесты для:
- TUI: rendering ListView/DetailView с mock archive, filters logic
- Web routes через FastAPI TestClient (built-in): `/healthz`, `/`, `/debates/<id>`, token auth
- SSE: mocked DebateState progression → проверить event sequence

Все тесты opt-in: пропускаются если `rich` или `fastapi` не установлены (через `pytest.importorskip`).

## Acceptance Criteria

- [ ] `tests/test_tui.py` — 4+ тестов: list filters, detail rendering, navigation, empty state. Используют `pytest.importorskip("rich")`
- [ ] `tests/test_web_routes.py` — 5+ тестов: healthz, list, detail, 404, token auth. `importorskip("fastapi")`
- [ ] `tests/test_web_sse.py` — 2+ тестов: SSE event sequence, disconnect handling
- [ ] `tests/test_smoke_it009.py` (optional) — `consult-mcp web` запускается, port слушает, healthz отвечает
- [ ] Без deps installed: тесты skipped не fail
- [ ] С deps: все passed

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | tests/test_tui.py |
| Создать  | tests/test_web_routes.py |
| Создать  | tests/test_web_sse.py |
| Создать  | tests/test_smoke_it009.py |

## Проверка

1. `pip install -e ".[dev]"` (без [tui]/[web]): `pytest -q` — UI tests skipped, others passed
2. `pip install -e ".[dev,tui,web]"`: `pytest -q` — все passed
3. `pytest -m smoke -v` (с deps): smoke passed
