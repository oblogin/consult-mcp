---
title: "C-01: SSE endpoint with push model + seq + reconnect"
task_id: "C-01"
block: "C — Web live tail (SSE)"
iteration: "IT-009"
status: pending
priority: Must
assignee: "programmer"
depends_on: [A-00, B-03]
blocks: [C-02, D-01]
estimated_size: M
date_created: "2026-05-03"
date_completed: ""
tags:
  - it009
  - web
  - sse
---

# C-01: SSE endpoint with push model

> Блок: [[it009-web-ui#Блок C Web live tail SSE|C — Web live tail (SSE)]]

> **Версия 1.1 (2026-05-03):** заменён polling каждые 2s на push model (asyncio.Queue + monotonic seq). Добавлены Last-Event-ID reconnect, heartbeat, refcount-pin. Race с stale-sweeper устранён архитектурно.

## Описание

`GET /debates/<id>/stream` — Server-Sent Events endpoint с **push model**:
- Каждый turn получает monotonic `seq: int` (incremented в loop)
- SSE event: `id: <seq>\nevent: turn\ndata: <json>\n\n`
- Reconnect через `Last-Event-ID` header → server отдаёт миссед events из spool/archive
- Heartbeat `: ping\n\n` каждые 15s (предотвращает таймауты прокси/браузера)
- Refcount-pin: пока ≥1 SSE subscriber attached, sweeper не убивает live debate из memory

Замена 2s polling на push устраняет три бага из ревью: (a) пропущенные turns при бурстах, (b) crash после stale-sweeper выгрузки completed debate, (c) double-emit/skip на mutation.

## Acceptance Criteria

### Push model

- [ ] Route `GET /debates/<id>/stream` returns `StreamingResponse(media_type="text/event-stream")`
- [ ] **НЕТ** polling `time.sleep(2)`. Используется `asyncio.Queue.get()` с awaitable subscribe через read-service `subscribe_turns(id, after_seq=N)` (определён в A-00)
- [ ] DebateStore эмитит turn-event в queue при appending в transcript (ОДНА строка изменения в `loop.py`)
- [ ] Каждый event имеет `id: <seq>` (monotonic)
- [ ] При completion → emit `event: completed\ndata: {state, terminated_by}\n\n` + close stream
- [ ] При state.state переход в `failed`/`cancelled` → analogous emit + close

### Reconnect

- [ ] Если client передал `Last-Event-ID: <N>` header → server отдаёт turns с seq > N **из spool/archive** (не только memory) перед переходом в live mode
- [ ] Если debate уже completed при connect — отдать full transcript из archive, без SSE стрима (`event: completed` сразу)

### Heartbeat

- [ ] Каждые 15s — emit `: heartbeat <iso8601>\n\n` (SSE comment, игнорируется client'ом)
- [ ] Если client disconnect (через `request.is_disconnected()` или `anyio.CancelScope`) — generator завершает iteration, releases queue

### Refcount-pin

- [ ] При subscribe → `DebateStore.pin(id)` increments refcount
- [ ] При unsubscribe (disconnect/error/completed) → `unpin(id)` в `finally`
- [ ] Stale-sweeper не убивает debates с `refcount > 0`
- [ ] Test: spawn SSE subscriber → trigger sweeper → debate остаётся в memory; close subscriber → next sweeper tick убирает

### Error handling

- [ ] Lookup state: memory first → archive fallback. Если не найден ни там ни там → 404
- [ ] Cookie session validation как у других routes (см. B-01)
- [ ] Cleanup при disconnect (через `anyio.CancelScope` или `asyncio.CancelledError`) — server не падает, ресурсы освобождены

### Tests

- [ ] Unit test через `httpx.AsyncClient` + `ASGITransport`: subscribe → push 3 turns в FakeDebateStore → assert 3 SSE events received with correct seq order
- [ ] Reconnect test: subscribe с `Last-Event-ID: 2` → assert получены только seq>=3
- [ ] Completion test: пушнуть turn, потом mark completed → assert получены `event: turn` + `event: completed`
- [ ] Disconnect cleanup test: client disconnect → server task exits, `unpin` вызван
- [ ] Heartbeat test: subscribe на 16+ секунд без turns → проверить что хотя бы один `: heartbeat` line отправлен

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/web/sse.py |
| Изменить | src/consult_mcp/web/routes.py |
| Изменить | src/consult_mcp/debate/state.py (Queue subscribe API + refcount pin/unpin) |
| Изменить | src/consult_mcp/debate/loop.py (emit в queue при appending turn) |
| Изменить | src/consult_mcp/ui_data.py (subscribe_turns API из A-00) |

## Проверка

1. `pytest tests/test_web_sse.py -v` — все passed
2. Real test: запустить `debate_run` → открыть `curl -N -H "Cookie: consult_session=..." http://127.0.0.1:5555/debates/<id>/stream` → видны events в порядке + heartbeat
3. После окончания debate — `event: completed` и stream закрывается
4. Disconnect клиента (Ctrl+C curl) — server не падает, в логах `unpin` вызвался
5. Concurrent test: 2 SSE subscribers на одном debate → оба получают одинаковые turns (broadcast, не steal)
