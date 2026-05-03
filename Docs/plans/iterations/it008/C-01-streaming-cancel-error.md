---
title: "C-01: Cancel + error handling + return contract"
task_id: "C-01"
block: "C — Cancellation + error handling"
iteration: "IT-008"
status: done
priority: Must
assignee: "programmer"
depends_on: [B-01, B-02]
blocks: [D-01]
estimated_size: S
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it008
  - streaming
  - cancellation
---

# C-01: Cancel + error handling + return contract

> Блок: [[it008-streaming#Блок C Cancellation + error handling|C — Cancellation + error handling]]

> **Версия 1.1 (2026-05-03):** расширено после ревью совета — добавлены: explicit return contract таксономия, cancel-race protection между turn-await и progress emit, council cancellation between stages, exception preservation partial transcript при unexpected error.

## Описание

Покрывает 4 connected concerns:

1. **Cancellation race в `debate_run`:** `request_cancel` может прилететь между завершением turn и emit progress. Wrapper должен проверять cancel ПОСЛЕ await turn и ДО report_progress, иначе клиент получит progress по уже отменённому debate.

2. **Council cancellation:** `council` сейчас 5-10 минут блокирующего вызова. Cancellation должен срабатывать **между stages** (Stage 1 → Stage 2 → Stage 3), не убивая subprocess. B-02 добавляет cancel checkpoint, C-01 — wiring и testing.

3. **Return contract таксономия:** unified shape для `debate_run` и council при любом исходе. Никогда не raise наружу — клиент должен получить валидный tool response.

4. **Partial transcript при exception:** если loop падает (CLI subprocess died, JSON parse error, OOM) на 15-й минуте — НЕ терять накопленный transcript. Wrap в try/except, сохранить state как `failed`, вернуть partial с error_message.

## Acceptance Criteria

### debate_run cancellation

- [ ] `debate_run` ждёт `task_handle` через `await` (не `await with timeout`)
- [ ] Перед каждым `await ctx.report_progress(...)` — проверка `CancellationRegistry.is_cancelled(debate_id)`. Если cancelled — `progress` НЕ emit'ится (race protection)
- [ ] Если loop завершился с `state.state == "cancelled"` → return `{"status": "cancelled", "debate_id": ..., "transcript": [...], "partial": true, "terminated_by": "cancel"}`

### Council cancellation (NEW)

- [ ] `council` принимает optional `debate_id` (если caller хочет cancellable council) или генерит internal `council_id` для регистрации в `CancellationRegistry`
- [ ] Между Stage 1 → Stage 2 → Stage 3 — explicit checkpoint `if registry.is_cancelled(id): return partial`
- [ ] Subprocess НЕ убивается mid-stage — cancel срабатывает только на границе stage
- [ ] README документирует: "council cancel works between stages, не во время LLM-вызова"
- [ ] Возврат при cancel: `{"status": "cancelled", "stage_failed": "stage_2", "stage1": {...}, "partial": true}`

### Return contract таксономия (NEW)

Зафиксировать **единый shape** для обоих тулов:

| Исход | Top-level status | Дополнительные поля |
|---|---|---|
| Успех (loop ok) | `success` | `transcript`, `terminated_by` ∈ {`max_turns`, `terminator`} |
| Cancellation (registry signal) | `cancelled` | `transcript`, `partial: true`, `terminated_by: "cancel"` |
| CLI failure (provider/network) | `failed` | `transcript` (partial), `error: {type, message}`, `partial: true` |
| Programming error (uncaught exc) | `failed` | `transcript` (partial), `error: {type: "internal", message: str(exc)}`, `partial: true` |

- [ ] **Никогда** не raise MCP error — все варианты выше валидный tool response
- [ ] `debate_run` следует таксономии
- [ ] `council` следует таксономии (адаптировано: `success` → `synthesis_done`, `cancelled` → `cancelled_at_stage_N`)

### Partial transcript при exception (NEW)

- [ ] Wrap `await run_debate_loop(...)` в `try / except Exception as exc:`
- [ ] В `except` блоке: пометить state как `failed`, сохранить partial transcript-so-far, вернуть `failed` shape
- [ ] Логировать `log.exception("debate_run unexpected error in loop")` для post-mortem
- [ ] Никогда не пробрасывать `Exception` наружу — клиент получает structured `failed` result

### Tests

- [ ] Cancel test (asyncio): spawn debate_run в background → 100ms → call debate_cancel → debate_run возвращает `status="cancelled"`, `partial=true`
- [ ] Cancel race test: cancel запросен между turn-finish и progress-emit → progress НЕ emit'ится, return shape корректный
- [ ] Mid-stream failure test: mock agent который raise после 1-го turn → debate_run возвращает `failed` с 1 saved turn в transcript
- [ ] Programming error test: simulate uncaught Exception в loop body → debate_run возвращает `failed` shape (не raise), partial transcript присутствует
- [ ] Council cancel test: запустить council, подать cancel signal → завершается со `cancelled_at_stage_2` и Stage 1 results

## Файлы

| Действие | Путь |
|----------|------|
| Изменить | src/consult_mcp/tools/debate_run.py |
| Изменить | src/consult_mcp/tools/council.py (cancel checkpoints + shape) |
| Изменить | src/consult_mcp/debate/loop.py (exception → save partial transcript before re-raise) |

## Проверка

1. Cancel test проходит для debate_run И council
2. Mid-stream failure test → возвращает `failed` shape с partial transcript ≥ 1 turn
3. Поведение consistent с debate_start (status field == DebateState.state mapped to client format)
4. README обновлён с разделом "Cancellation semantics" — explicit per tool boundary
