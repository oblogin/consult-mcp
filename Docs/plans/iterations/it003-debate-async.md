---
title: "IT-003: Async debate — round-robin + council + persistence"
iteration_id: "IT-003"
version: "1.0"
status: done
date_created: "2026-05-03"
date_completed: "2026-05-03"
author: "claude"
estimated_effort: "2-3 weeks (~14 atomic tasks)"
depends_on: [IT-001, IT-002]
tags:
  - plan
  - iteration
  - debate
  - async
  - consult-mcp
---

# IT-003: Async debate

## Контекст

**Что есть сейчас:**
- IT-001: agents, personas, FastMCP server, `consult`, `consult_parallel`
- IT-002: `codereview`, `consensus`, `challenge`, `implement` + helpers `_common.py`
- `BaseCLIAgent.run()` поддерживает `cwd` + `allow_mutations`
- Persona registry, JSON config, hot-reload через restart
- Все 5 синхронных тулзов отрабатывают за seconds-minutes

**Чего НЕ существует:**
- Stateful background tasks внутри MCP-сервера (все текущие тулзы блокируют caller до ответа)
- Механики `debate_id` lookup → state поллинг
- Round-robin orchestration (один speaker за turn, остальные видят его ответ)
- Boolean tree terminator с DONE-маркером, max_turns hard cap, external cancel
- 3-stage council (independent → peer-rank → synthesis) как atomic tool
- SQLite persistence для архива завершённых debates
- Cancel-by-id механики (нужен generation counter)

**Цель:**
По завершении IT-003 пользователь может запустить debate из 2-6 агентов через `debate_start(...)`, получить `debate_id` мгновенно, затем поллить через `debate_status(debate_id)` пока debate не завершится (max_turns / DONE / cancel / all_slots_down). Полные транскрипты сохраняются в `~/.consult-mcp/archive.db`. Также появляется `council(agents, question)` — 3-stage atomic tool (вдохновлён llm-council-mcp): N независимых ответов → каждый ранжирует чужие → один из агентов синтезирует verdict. Это покрывает оба пути: длинный auto-debate и compact 1-call multi-stage analysis.

---

## Принятые решения

| # | Вопрос | Решение |
|---|--------|---------|
| 1 | Где живёт state активных debates | In-memory dict `_DEBATES: dict[id, DebateState]` в module-level synchronization. Без сохранения между restart'ами сервера (broken debates после рестарта = lost). |
| 2 | Persistence только completed | Да. SQLite пишется только когда debate переходит в финальное состояние (completed/cancelled/error). Активный debate не пишется на диск (избегаем lock contention). |
| 3 | Background task lifecycle | `asyncio.create_task()` в FastMCP event loop. Task держится через `_DEBATES[id].task_handle`. Cancel через `task.cancel()` + generation counter check. |
| 4 | Stale debate cleanup | Каждые 10 минут (через `asyncio.create_task` heartbeat) — debates старше 1 часа в running state mark как `error` с `stale=true`. Процесс продолжает жить (мы не убиваем asyncio task — она сама проверит флаг). |
| 5 | History truncation | Speaker видит первый turn (load-bearing framing) + последние `history_window-1` turns. Default `history_window=6`, `max_turns=10` (window ≤ max_turns обычно). Параметризуется в `debate_start`. |
| 6 | Архив schema | Денормализованный — одна таблица `debates` с JSON-полем `transcript`. Простая schema, удобная для replay. |
| 7 | Council vs debate | Council — atomic call (3-stage в одном invocation, синхронный для caller, ~min latency). Debate — async с polling (long-running, max_turns × per_turn_latency). Разные use cases. |
| 8 | Versioning | Bump к `0.3.0` (semver MINOR — добавление tools, без breaking changes к IT-001/IT-002 API) |
| 9 | Cancel granularity | По debate_id (не глобальный). External cancel — отдельный tool `debate_cancel(debate_id)`. Internal через `task.cancel()`. |
| 10 | Resource limits | `MAX_ACTIVE_DEBATES=5` (env override `CONSULT_MCP_MAX_ACTIVE_DEBATES`). При попытке `debate_start` сверх лимита — error type=resource_limit. Защита от случайного fork-bomb через chained tool calls. Применяется к sum(active debates + active council invocations). |

---

## Обзор блоков

| Блок | Название | Задач | Зависит от | Исполнитель |
|------|----------|:-----:|------------|-------------|
| A    | State + cancellation | 3 | IT-002 | programmer |
| B    | Termination logic | 2 | A | programmer |
| C    | Round-robin loop | 2 | A, B | programmer |
| D    | Debate tools (start/status/cancel/list/replay) | 4 | C, E | programmer |
| E    | SQLite archive | 2 | A | programmer |
| F    | Council 3-stage | 1 | A | programmer |
| G    | Tests & docs | 2 | D, F | programmer |
| **Итого** | | **16** | | |

---

## Блок A: State + cancellation

Stateful infrastructure. `DebateState` — главный объект (transcript, состояние, settings, generation_counter). In-memory store `_DEBATES`. Async lifecycle helpers.

| Задача | Название | Размер | Зависит от | Блокирует |
|--------|----------|:------:|------------|-----------|
| [A-01](./it003/A-01-debate-state.md) | DebateState dataclass | M | -- | A-02, A-03, B-01, C-01, D-01, E-01, F-01 |
| [A-02](./it003/A-02-debate-store.md) | In-memory store + lookup | S | A-01 | A-03, D-01, D-02, D-03, D-04 |
| [A-03](./it003/A-03-cancellation.md) | Cancellation generation counter | S | A-02 | C-01, D-03 |

---

## Блок B: Termination logic

Boolean tree terminator с DONE word-boundary detection (паттерн из MultiAgentTools.cpp). Используется внутри round-robin loop.

| Задача | Название | Размер | Зависит от | Блокирует |
|--------|----------|:------:|------------|-----------|
| [B-01](./it003/B-01-terminator-tree.md) | Boolean tree terminator | M | A-01 | C-01 |
| [B-02](./it003/B-02-done-detector.md) | DONE word-boundary detection | S | -- | B-01, C-01 |

---

## Блок C: Round-robin loop

Ядро debate'а — core async loop. Каждый turn: pick next live speaker, build prompt, invoke agent, append to transcript, check termination, check cancel.

| Задача | Название | Размер | Зависит от | Блокирует |
|--------|----------|:------:|------------|-----------|
| [C-01](./it003/C-01-roundrobin-loop.md) | Round-robin core loop | M | A-03, B-01, B-02 | D-01 |
| [C-02](./it003/C-02-history-truncation.md) | History truncation strategy | S | C-01 | -- |

---

## Блок D: Debate tools

Четыре MCP-инструмента (start/status/cancel/list/replay) которые манипулируют state из A. Тонкие — основная логика в A/C.

| Задача | Название | Размер | Зависит от | Блокирует |
|--------|----------|:------:|------------|-----------|
| [D-01](./it003/D-01-debate-start.md) | debate_start tool | M | C-01, E-01 | G-01 |
| [D-02](./it003/D-02-debate-status.md) | debate_status tool | S | A-02 | G-01 |
| [D-03](./it003/D-03-debate-cancel.md) | debate_cancel tool | S | A-03 | G-01 |
| [D-04](./it003/D-04-debate-list-replay.md) | debate_list + debate_replay | S | A-02, E-02 | G-01 |

---

## Блок E: SQLite archive

Persistence только для completed debates. Используется в `debate_replay` (D-04) и при finalize в `debate_start` (D-01).

| Задача | Название | Размер | Зависит от | Блокирует |
|--------|----------|:------:|------------|-----------|
| [E-01](./it003/E-01-archive-schema.md) | SQLite schema + migration | S | A-01 | D-01, E-02 |
| [E-02](./it003/E-02-archive-readwrite.md) | Archive read/write helpers | S | E-01 | D-01, D-04 |

---

## Блок F: Council 3-stage

Atomic alternative к debate. 3 stages в одном вызове: independent (parallel) → cross-rank (parallel, anonymized) → synthesis (single agent).

| Задача | Название | Размер | Зависит от | Блокирует |
|--------|----------|:------:|------------|-----------|
| [F-01](./it003/F-01-council-tool.md) | council 3-stage tool | M | IT-002/A-01 | G-01 |

---

## Блок G: Tests & docs

| Задача | Название | Размер | Зависит от | Блокирует |
|--------|----------|:------:|------------|-----------|
| [G-01](./it003/G-01-tests.md) | Integration tests | M | D-01, D-02, D-03, D-04, F-01 | G-02 |
| [G-02](./it003/G-02-docs.md) | README + CHANGELOG | S | G-01 | -- |

---

## Граф зависимостей

```
A-01 ──┬── A-02 ── A-03 ──┐
       │                  │
       │                  ├── C-01 ── C-02
       │       B-02 ──┐   │              │
       │              ├── B-01 ──────────┤
       │              │                  │
       └── E-01 ── E-02 ──────┐          │
                              │          │
                              ├── D-01 ──┤
                              │          ├── G-01 ── G-02
                              ├── D-02 ──┤
                              ├── D-03 ──┤
                              ├── D-04 ──┤
                              │          │
                              └── F-01 ──┘
```

---

## Затронутые файлы

```
C:/Users/oblog/.consult-mcp/
├── src/consult_mcp/
│   ├── debate/
│   │   ├── __init__.py                     (A-01)
│   │   ├── state.py                        (A-01, A-02, A-03)
│   │   ├── terminator.py                   (B-01, B-02)
│   │   ├── loop.py                         (C-01, C-02)
│   │   └── archive.py                      (E-01, E-02)
│   ├── tools/
│   │   ├── debate_start.py                 (D-01)
│   │   ├── debate_status.py                (D-02)
│   │   ├── debate_cancel.py                (D-03)
│   │   ├── debate_list.py                  (D-04)
│   │   ├── debate_replay.py                (D-04)
│   │   └── council.py                      (F-01)
│   └── server.py                           (D-*: register heartbeat)
├── tests/
│   └── test_smoke_it003.py                 (G-01)
├── README.md                               (G-02)
├── CHANGELOG.md                            (G-02)
└── pyproject.toml                          (A-01: bump to 0.3.0)
```

---

## MVP Scope

- `debate_start(agents=["claude","codex","gemini"], topic="Should we use GAS?", max_turns=10)` возвращает `{debate_id, started_at}` за < 1 секунду
- `debate_status(debate_id)` через 30 секунд показывает progress (turn 2 of 6 в running state)
- Через ~3-5 минут `debate_status` показывает `state="completed"`, `terminated_by` и full transcript
- `debate_cancel(debate_id)` на running debate → state становится cancelled, terminated_by="cancel"
- После рестарта сервера `debate_replay(debate_id)` (для completed debate) возвращает архивный transcript из SQLite
- `council(agents=["claude","codex","gemini"], question="...")` возвращает результат 3-stage за ~5-10 минут (3× более медленный чем consult_parallel)
- Stale debate (>1 hour idle) автоматически перевёрнут в state=error при cleanup tick

## Полная версия (после MVP)

- IT-004: planner, diff_review, apilookup
- Streaming progress notifications для debate (через MCP progress)
- Pause/resume для debate (помимо cancel)
- Web UI / dashboard для просмотра архива
- Multi-process workers для CPU-bound debate (вместо single asyncio loop)
- Adaptive history window (token-budget aware)
