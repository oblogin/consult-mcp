---
title: "A-00: Architecture spike — read model + live data flow + threat model"
task_id: "A-00"
block: "A — Web UI core"
iteration: "IT-009"
status: pending
priority: Must
assignee: "programmer"
depends_on: []
blocks: [A-01, B-01]
estimated_size: S
date_created: "2026-05-03"
date_completed: ""
tags:
  - it009
  - spike
  - architecture
  - security
---

# A-00: Architecture spike

> Блок: [[it009-web-ui#Блок A Web UI core|A — Web UI core]]

## Описание

**Зачем добавлено:** ревью совета (claude+codex+gemini, 2026-05-03) выявил 4 фундаментальных вопроса архитектуры, без которых план реализации хрупкий:

1. **Live data flow** — `consult-mcp web` запускается **отдельным процессом** от MCP-сервера. Он НЕ видит in-memory `DebateStore`. Откуда берутся live updates для running debates?
2. **Read model duplication** — TUI и Web (был план обоих) дублировали бы list/detail/filter логику. Decision принят дропнуть TUI, но read service layer всё равно нужен (даёт изоляцию SQLite query логики от UI)
3. **Threat model** — DNS rebinding bypass на 127.0.0.1, XSS через LLM output, token-in-URL leakage. Каждое требует отдельного контроля. Нужен документированный полный set defenses
4. **SSE delivery model** — polling каждые 2s race с stale-sweeper и архивной миграцией. Нужен push model (asyncio.Queue/Event) с monotonic seq + Last-Event-ID для reconnect

**Это не код-таска, а design-таска** — документ + 1-2 исследовательских probe. Кодинг A-01+ НЕ начинается до апрува результатов.

## Acceptance Criteria

### Live data flow

- [ ] Документ `Docs/web-ui-architecture.md` содержит секцию «Live state source» с эмпирически проверенным выбором:
  - **Option A:** Web запускается **в одном процессе** с MCP-сервером (subcommand `consult-mcp serve --web` объединяет MCP stdio и HTTP server)
  - **Option B:** MCP-сервер пишет turn-events в JSONL spool file (`~/.consult-mcp/live/<debate_id>.jsonl`), Web tail'ит этот файл
  - **Option C:** Web показывает только archived state, no live tail (degraded UX)
- [ ] Decision записан с обоснованием. Рекомендация ревью — Option B (loose coupling, processes can be killed independently, archive остаётся source of truth для completed)
- [ ] **Probe:** написать минимальный JSONL spool в `debate/loop.py` (1 turn = 1 JSON line). Замерить performance overhead (<5ms/turn). Если spool становится частью runtime — это влияет на A-01

### Threat model

- [ ] Секция `Threat model` в `Docs/web-ui-architecture.md` явно перечисляет:
  - **DNS rebinding:** mitigation = Host header allowlist `{127.0.0.1, localhost, [::1]}` через middleware. Reject other hosts с 421 Misdirected Request
  - **XSS через LLM output:** mitigation = `bleach.clean()` поверх `markdown-it-py(html=False)` + CSP `default-src 'self'; script-src 'self'` + `Referrer-Policy: no-referrer`
  - **Token in URL leak:** mitigation = `?token=...` только на `/auth` route → `HttpOnly; SameSite=Strict` cookie + 302 redirect → cookie auth для всех subsequent. Token ≥ 256 bits (`secrets.token_urlsafe(32)`), compare via `secrets.compare_digest`
  - **0.0.0.0 footgun:** mitigation = hardcode 127.0.0.1 в subcommand. `--host` параметр требует `--i-know-what-im-doing` flag
  - **External link Referer leak:** mitigation = `Referrer-Policy: no-referrer` global header + `rel="noopener noreferrer"` на все ссылки в шаблонах
- [ ] Все mitigations будут реализованы в A-01 (scaffold) — A-00 только документирует contract

### SSE delivery model

- [ ] Секция `SSE contract` в `Docs/web-ui-architecture.md`:
  - Push model через `asyncio.Queue` (per-subscriber) или broadcast — НЕ polling
  - Каждый turn получает monotonic `seq: int` (incremented в loop)
  - SSE event format: `id: <seq>\nevent: turn\ndata: <json>\n\n`
  - Reconnect через `Last-Event-ID` header → server отдаёт миссед events из archive/spool
  - Heartbeat: `: ping\n\n` каждые 15s (предотвращает прокси-таймауты)
  - Refcount-pin debate в memory пока ≥1 SSE subscriber attached (sweeper не убивает live debate с подписчиками)

### Read service layer

- [ ] Секция `Read service` в `Docs/web-ui-architecture.md`:
  - `consult_mcp/ui_data.py` — единый read API: `list_debates(filters, cursor, limit)`, `get_debate(id)`, `subscribe_turns(id, after_seq)`
  - Web (B-01..B-03) и SSE (B-04..B-05) используют только этот layer — никакого прямого SQL в routes
  - `list_debates` использует **keyset pagination** (`WHERE created_at < :cursor LIMIT N`), НЕ OFFSET
  - SQLite индексы: `(created_at DESC)`, `(agent, created_at DESC)`, `(state, created_at DESC)` создаются миграцией в A-01

### SQLite concurrency

- [ ] Секция `SQLite concurrency`:
  - `PRAGMA journal_mode=WAL` включается при первом open writer connection
  - `PRAGMA busy_timeout=5000` (5s) для всех connections
  - Read connections — read-only `?mode=ro` URL flag (если SQLite version supports)
  - Документировано что read во время write безопасно с WAL

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | Docs/web-ui-architecture.md |
| (probe)  | временный JSONL spool patch в `debate/loop.py` для measurement (отдельный branch) |

## Проверка

1. `Docs/web-ui-architecture.md` существует, содержит все 5 секций (Live state source / Threat model / SSE contract / Read service / SQLite concurrency)
2. Решение по live data flow принято с обоснованием, не «выбираем по ходу»
3. Probe overhead spool < 5ms/turn — измерено
4. Все downstream tasks (A-01..C-02) пересмотрены против этого документа — acceptance criteria обновлены при необходимости
