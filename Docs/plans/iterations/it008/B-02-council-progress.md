---
title: "B-02: council with progress hooks + cancellation"
task_id: "B-02"
block: "B — Streaming variants"
iteration: "IT-008"
status: done
priority: Should
assignee: "programmer"
depends_on: [A-02]
blocks: [C-01, D-01]
estimated_size: S
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it008
  - streaming
  - cancellation
---

# B-02: council with progress hooks + cancellation

> Блок: [[it008-streaming#Блок B Streaming variants|B — Streaming variants]]

> **Версия 1.1 (2026-05-03):** добавлены cancellation checkpoints между stages после ревью совета. Council 5-10 минут блокирующий вызов сейчас не отменяется — это HIGH issue.

## Описание

Существующий `council` тул получает:
1. **optional `ctx: Context` параметр** — после каждого stage emit progress (1/3, 2/3, 3/3) + info message
2. **optional `council_id: str` параметр** (или auto-generated) — регистрируется в `CancellationRegistry`. Между Stage 1 → 2 → 3 — checkpoint: если cancelled, return partial с информацией о завершённой стадии

Backward compat: если ctx None И council_id не передан → поведение не меняется (как до 1.1).

Cancellation НЕ убивает subprocess mid-stage (graceful между stages).

## Acceptance Criteria

### Progress hooks

- [ ] `tools/council.py` сигнатура расширена: `ctx: Context | None = None`, `council_id: str | None = None` параметры (FastMCP инжектит ctx)
- [ ] После Stage 1: `await safe_progress(ctx, 1, 3, f"Stage 1: {succeeded}/{total} succeeded")` через `_streaming.py` bridge (A-02)
- [ ] После Stage 2: progress(2, 3) + info с `parse_summary`
- [ ] После Stage 3: progress(3, 3) + info с chairman name
- [ ] Backpressure: progress на границе **stage**, НЕ per-persona (per Decision #5)

### Cancellation между stages (NEW)

- [ ] Если `council_id` не передан → auto-generate (uuid4) и **зарегистрировать** в `CancellationRegistry` для возможности cancel из другого вызова. ID возвращается в final response для caller'а
- [ ] **Checkpoint** между Stage 1 → Stage 2: `if registry.is_cancelled(council_id): return cancelled_shape(stage_failed="stage_2", stage1=stage1_results)`
- [ ] **Checkpoint** между Stage 2 → Stage 3: то же самое, `stage_failed="stage_3"`
- [ ] При нормальном завершении или cancel → `registry.release(council_id)` (no leak)
- [ ] Subprocess **не убивается** mid-stage — checkpoint проверяется только после полного завершения stage

### Failure shape (consistent с C-01 таксономией)

- [ ] При cancel: `{"status": "cancelled", "council_id": ..., "stage_failed": "stage_N", "stage1": [...], "stage2"?: [...], "partial": true}`
- [ ] При complete: `{"status": "success", "council_id": ..., "stage1": [...], "stage2": [...], "stage3": {...}, "chairman": ...}`

### Tests

- [ ] Existing council tests продолжают проходить (backward compat — без ctx и council_id, поведение тоже)
- [ ] Новый test: mock ctx → 3 progress events после каждого stage в правильном порядке
- [ ] Cancel test: запустить council в asyncio task → после Stage 1 запросить cancel через registry → council возвращает `cancelled` shape со `stage_failed="stage_2"` и stage1 results присутствуют
- [ ] Without ctx, but with council_id + cancel — должен работать (cancel независим от progress)

## Файлы

| Действие | Путь |
|----------|------|
| Изменить | src/consult_mcp/tools/council.py |
| Изменить | tests/test_tool_council.py (новые mock-progress test + cancel test) |

## Проверка

1. `pytest tests/test_tool_council.py -v` — все passed (новые + existing)
2. Mock test: 3 progress events received in order
3. Cancel test: cancel between Stage 1 и 2 → council возвращает partial с stage1 ok и `cancelled_at_stage_2`
4. Без ctx и без council_id — council ведёт себя identically как до изменения
