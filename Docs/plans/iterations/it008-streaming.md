---
title: "IT-008: Streaming progress notifications for async tools"
iteration_id: "IT-008"
version: "1.1"
status: done
date_created: "2026-05-03"
date_completed: "2026-05-03"
author: "claude"
estimated_effort: "3-4 days (~8 atomic tasks)"
depends_on: [IT-003]
tags:
  - plan
  - iteration
  - streaming
  - mcp
  - consult-mcp
---

# IT-008: Streaming progress notifications

> **Версия 1.1 (2026-05-03):** добавлен A-00 spike для эмпирического определения FastMCP/MCP client поведения; снято противоречие Decision #2 vs A-01 (callback-в-loop wins); добавлены cancellation для council, явный return contract таксономия, preserve partial transcript на exception. Estimated effort повышен с 2-3 до 3-4 дней. См. отдельные таски за деталями.

## Контекст

**Что есть сейчас:**
- `debate_start` возвращается мгновенно с `debate_id`; loop работает в background
- Caller поллит `debate_status(id)` для прогресса
- `council` блокирует caller на 5-10 минут без feedback
- MCP-протокол поддерживает `notifications/progress` JSON-RPC сообщения только если клиент передал `progressToken` в `_meta`
- FastMCP экспозит `Context` параметр в tool с `ctx.report_progress()` и `ctx.info()` методами
- **Известный риск (1.1):** многие MCP клиенты имеют read timeout (~60s) на `CallToolRequest`, и progress notifications его обычно НЕ сбрасывают. Это может фундаментально ограничить применимость `debate_run` для длинных дебатов

**Чего НЕ существует:**
- Long-running streaming-варианта debate (`debate_run`)
- Wiring между `run_debate_loop` и progress callback
- Progress hooks в `council` (3 stages → 3 progress events)
- Cancellation для `council` (5-10 минут блокирующий вызов сейчас не отменяется)
- Документированного контракта поведения FastMCP Context при disconnect / без progressToken

**Цель:**
По завершении IT-008 пользователь имеет `debate_run(...)` — single MCP call который ждёт окончания debate и пушит прогресс после каждого turn. `council` тоже получает progress hooks (3 stages) И cancellation между stages. `debate_start` остаётся для async use case. Перед стартом реализации (A-00 spike) эмпирически зафиксирован контракт FastMCP Context, чтобы избежать догадочного дизайна.

---

## Принятые решения

| # | Вопрос | Решение |
|---|--------|---------|
| 1 | Заменять `debate_start` или добавлять `debate_run`? | Добавлять. **Сосуществование:** `debate_start` = durable async API; `debate_run` = convenience foreground streaming, **non-resumable** (disconnect = cancel) |
| 2 | Где живёт streaming logic (1.1) | `run_debate_loop` принимает optional `progress_callback: AsyncCallable[[int, int, str], None]`. Wrapper НЕ polls state — loop сам знает границы turn'ов. Старая формулировка «не меняем loop» отменена |
| 3 | Progress payload | `await ctx.report_progress(progress=turns_done, total=max_turns)` + `await ctx.info(msg)`. **Async** методы, требуют `await` |
| 4 | Cancellation | Через `CancellationRegistry.request_cancel(id)`. Streaming-tool наблюдает (1) после await turn ПЕРЕД emit progress (race protection); (2) `council` checkpoint между Stage 1/2/3 |
| 5 | Backpressure (1.1) | Прогресс на границе **turn** (debate) и **stage** (council). НЕ per-persona в council. ~3-10 emits на сессию |
| 6 | Council streaming | optional `Context` параметр — backward compat. Без нового тула. Также cancellation между stages (новое) |
| 7 | FastMCP contract (1.1, NEW) | Зафиксирован эмпирически в A-00 spike. Bridge helper в A-02 wraps `report_progress` с safe-fallback (flag-after-first-error) |
| 8 | Failure semantics (1.1, NEW) | Unified return contract таксономия: `success` / `cancelled` / `failed` shapes. **Никогда** не raise наружу. Partial transcript сохраняется при любой ошибке |
| 9 | Disconnect / reconnect (1.1, NEW) | `debate_run` non-resumable: disconnect = cancel debate. Для resumable use остаётся `debate_start` |
| 10 | Versioning | Bump к `0.8.0` |

---

## Обзор блоков

| Блок | Название | Задач | Зависит от | Исполнитель |
|------|----------|:-----:|------------|-------------|
| A    | FastMCP Context integration | 3 | IT-003 | programmer |
| B    | Streaming variants of tools | 2 | A | programmer |
| C    | Cancellation + error handling | 1 | B | programmer |
| D    | Tests & docs | 2 | C | programmer |
| **Итого** | | **8** | | |

---

## Блок A: FastMCP Context integration

| Задача | Название | Размер | Зависит от | Блокирует |
|--------|----------|:------:|------------|-----------|
| [A-00](./it008/A-00-fastmcp-spike.md) | FastMCP Context behavior spike | XS | -- | A-01, A-02, B-01 |
| [A-01](./it008/A-01-loop-progress-callback.md) | Loop accepts progress_callback | S | A-00 | A-02, B-01 |
| [A-02](./it008/A-02-fastmcp-context-bridge.md) | FastMCP Context bridge helper | S | A-00, A-01 | B-01, B-02 |

---

## Блок B: Streaming variants

| Задача | Название | Размер | Зависит от | Блокирует |
|--------|----------|:------:|------------|-----------|
| [B-01](./it008/B-01-debate-run-tool.md) | debate_run streaming tool | M | A-02 | C-01, D-01 |
| [B-02](./it008/B-02-council-progress.md) | council with progress hooks + cancellation | S | A-02 | C-01, D-01 |

---

## Блок C: Cancellation + error handling

| Задача | Название | Размер | Зависит от | Блокирует |
|--------|----------|:------:|------------|-----------|
| [C-01](./it008/C-01-streaming-cancel-error.md) | Cancel + error + return contract таксономия | S | B-01, B-02 | D-01 |

---

## Блок D: Tests & docs

| Задача | Название | Размер | Зависит от | Блокирует |
|--------|----------|:------:|------------|-----------|
| [D-01](./it008/D-01-tests.md) | Unit + smoke tests + real-client validation | M | B-01, B-02, C-01 | D-02 |
| [D-02](./it008/D-02-docs.md) | README + CHANGELOG | S | D-01 | -- |

---

## Граф зависимостей

```
A-00 ── A-01 ── A-02 ──┬── B-01 ── C-01 ──┐
                       │                   ├── D-01 ── D-02
                       └── B-02 ───────────┘
```

---

## Затронутые файлы

```
C:/Users/oblog/.consult-mcp/
├── src/consult_mcp/
│   ├── debate/
│   │   └── loop.py                     (A-01: progress_callback param + exception preserves partial)
│   ├── tools/
│   │   ├── debate_run.py               (B-01: new streaming tool)
│   │   ├── council.py                  (B-02: optional ctx + cancel checkpoints)
│   │   ├── _streaming.py               (A-02: shared Context bridge)
│   │   └── _spike_progress.py          (A-00: temporary, removed after spike)
├── Docs/
│   └── fastmcp-streaming-contract.md   (A-00)
├── tests/
│   ├── test_streaming.py               (D-01)
│   └── test_smoke_it008.py             (D-01: real-client smoke)
├── README.md                           (D-02)
├── CHANGELOG.md                        (D-02)
└── pyproject.toml                      (A-01: bump to 0.8.0)
```

---

## MVP Scope

- A-00 spike зафиксировал реальное поведение FastMCP / MCP-клиентов до начала кодинга
- `debate_run(...)` single MCP call, returns when finished, emits per-turn progress (если клиент supports)
- `debate_start` сохраняется для async use case
- `council` принимает optional Context — 3 stage progress + cancellation между stages
- Cancellation race protection в `debate_run`; cancel checkpoints в `council`
- Unified return contract: `success` / `cancelled` / `failed` shapes; никогда не raise наружу
- Partial transcript сохраняется при exception
- В Claude Code видны live updates "Turn 4/10 — codex finished"
- Real-client smoke (CC + хотя бы один другой клиент) подтверждает что progress реально доходят

## Полная версия (после MVP)

- Streaming для `consult_parallel` (per-agent completion events)
- Streaming для `implement` — text-delta updates
- Cancellation от самого streaming-caller'а через `notifications/cancelled`
- Bidirectional channel для interactive debate (caller injects steering message)
- Keep-alive heartbeat если spike покажет что progress notifications не сбрасывают client read timeout
