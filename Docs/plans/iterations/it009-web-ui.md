---
title: "IT-009: Web UI — FastAPI dashboard with live tail"
iteration_id: "IT-009"
version: "1.1"
status: draft
date_created: "2026-05-03"
date_completed: ""
author: "claude"
estimated_effort: "1.5-2 weeks (~9 atomic tasks)"
depends_on: [IT-003, IT-006]
tags:
  - plan
  - iteration
  - web
  - consult-mcp
---

# IT-009: Web UI — FastAPI dashboard

> **Версия 1.1 (2026-05-03):** TUI dropped после ревью совета (claude+codex+gemini единогласно — drop). TUI таски сохранены в `it009/_dropped_tui/` для возможного восстановления отдельной итерацией. Существенная архитектурная переработка: добавлен A-00 spike (live data flow + threat model + SSE contract + read service + SQLite WAL); B-01 расширен полным security stack (DNS rebinding, cookie auth, CSP); C-01 заменён с polling на push model. Estimated effort 1-2 недели (10 задач) → 1.5-2 недели (9 задач), но reliability существенно выше.

## Контекст

**Что есть сейчас:**
- IT-006 даёт `debate_export` для markdown — закрывает 80% read use case
- IT-003 положил архив в SQLite `~/.consult-mcp/archive.db`
- Live debates наблюдаются только через MCP poll
- Нет standalone-просмотрщика для случаев "хочу полистать 50 архивных debates без MCP-клиента"
- Нет live tail для running debates с auto-refresh

**Чего НЕ существует:**
- Localhost web dashboard с list/detail/live tail
- Filter UI (по дате, agent, state)
- Server-Sent Events (SSE) для live updates
- Read service layer изолирующий SQLite query логику от UI
- Документированной threat model для localhost web сервера

**Цель:**
По завершении IT-009 пользователь имеет `consult-mcp web` — FastAPI на `127.0.0.1:5555` (port env-overridable) с list page (filters + keyset pagination), detail page с rendered transcript (XSS-safe через bleach), live tail через SSE для running debates. Read-only, защищённый cookie session + Host-header allowlist + CSP + Referrer-Policy. Optional dependency `[web]` — default install не тянет fastapi.

**TUI выкинут из этой итерации** — все 3 ревью-агента сошлись что web покрывает те же use cases (`ssh -L 5555:localhost:5555` для remote машин), и двойная поддержка удваивает test matrix без proportional value. Сохранён в `it009/_dropped_tui/` на случай возврата.

---

## Принятые решения

| # | Вопрос | Решение |
|---|--------|---------|
| 1 | TUI vs Web (1.1) | **Только Web.** TUI выкинут — `ssh -L` покрывает remote use case |
| 2 | Web framework | FastAPI + Jinja2. Async-native |
| 3 | Web frontend | Server-rendered Jinja templates + JS только для SSE consumer (~150-300 строк vanilla JS — это НЕ "minimum", честно бюджетируется) |
| 4 | Live updates (1.1) | SSE c **push model** (asyncio.Queue), monotonic seq, Last-Event-ID reconnect, heartbeat. **НЕ** polling каждые 2s |
| 5 | Web security (1.1) | 127.0.0.1 hardcoded (`--host` требует `--i-know-what-im-doing`); Host-header allowlist middleware (anti-DNS-rebinding); cookie session (token в URL только на /auth → cookie + redirect); CSP `default-src 'self'`; Referrer-Policy: no-referrer |
| 6 | XSS защита (1.1, NEW) | `bleach.clean()` поверх `markdown-it-py(html=False)` для transcript rendering. CSP — defense-in-depth |
| 7 | Optional deps (1.1) | `[project.optional-dependencies] web = ["fastapi>=0.100", "uvicorn>=0.20", "jinja2>=3.0", "bleach>=6.0", "markdown-it-py>=3.0"]` |
| 8 | Subcommand | `consult-mcp web` через argparse |
| 9 | Live data flow (1.1, NEW) | Determined в A-00 spike. Default — JSONL spool (`~/.consult-mcp/live/<id>.jsonl`), SSE tail'ит spool. Loose coupling, processes independent |
| 10 | Read service layer (1.1, NEW) | `consult_mcp/ui_data.py` — единый read API. Routes тонкие. Keyset pagination, не OFFSET. Indexes на (created_at), (agent, created_at), (state, created_at) |
| 11 | SQLite concurrency (1.1, NEW) | `PRAGMA journal_mode=WAL` + `busy_timeout=5000` |
| 12 | Filters | Date range, agent, state. URL query params |
| 13 | Versioning | Bump к `0.9.0` |

---

## Обзор блоков

| Блок | Название | Задач | Зависит от | Исполнитель |
|------|----------|:-----:|------------|-------------|
| A    | Architecture spike | 1 | -- | programmer |
| B    | Web UI core (read pages) | 3 | A | programmer |
| C    | Web live tail (SSE) | 2 | B | programmer |
| D    | Tests & docs | 2 | C | programmer |
| **Итого** | | **8** | | |

---

## Блок A: Architecture spike

| Задача | Название | Размер | Зависит от | Блокирует |
|--------|----------|:------:|------------|-----------|
| [A-00](./it009/A-00-architecture-spike.md) | Read model + live data flow + threat model + SSE contract | S | -- | B-01, C-01 |

---

## Блок B: Web UI core

| Задача | Название | Размер | Зависит от | Блокирует |
|--------|----------|:------:|------------|-----------|
| [B-01](./it009/B-01-web-app-scaffold.md) | FastAPI scaffold + security hardening + optional dep | M | A-00 | B-02 |
| [B-02](./it009/B-02-web-list-page.md) | List page with keyset pagination + filters + indexes | M | B-01 | B-03, C-01 |
| [B-03](./it009/B-03-web-detail-page.md) | Detail page with bleach-sanitized transcript | M | B-02 | C-01, D-01 |

---

## Блок C: Web live tail

| Задача | Название | Размер | Зависит от | Блокирует |
|--------|----------|:------:|------------|-----------|
| [C-01](./it009/C-01-sse-endpoint.md) | SSE endpoint with push model + seq + reconnect | M | A-00, B-03 | C-02, D-01 |
| [C-02](./it009/C-02-detail-live-tail.md) | Detail page consumes SSE with reconnect-backoff | S | C-01 | D-01 |

---

## Блок D: Tests & docs

| Задача | Название | Размер | Зависит от | Блокирует |
|--------|----------|:------:|------------|-----------|
| [D-01](./it009/D-01-tests.md) | Unit tests + httpx.AsyncClient + ASGITransport SSE pattern + XSS injection | M | B-03, C-02 | D-02 |
| [D-02](./it009/D-02-docs.md) | README + CHANGELOG + security notes | S | D-01 | -- |

---

## Граф зависимостей

```
A-00 ──┬── B-01 ── B-02 ── B-03 ── C-01 ── C-02 ──┐
       │                                           │
       └─────────────────────────────────────────── D-01 ── D-02
```

---

## Затронутые файлы

```
C:/Users/oblog/.consult-mcp/
├── src/consult_mcp/
│   ├── web/
│   │   ├── __init__.py                 (B-01)
│   │   ├── app.py                      (B-01: FastAPI app + middleware stack)
│   │   ├── security.py                 (B-01: host-allowlist, cookie auth, CSP)
│   │   ├── routes.py                   (B-02, B-03, C-01)
│   │   ├── sse.py                      (C-01)
│   │   └── templates/
│   │       ├── base.html               (B-02)
│   │       ├── list.html               (B-02)
│   │       └── detail.html             (B-03, C-02)
│   ├── ui_data.py                      (A-00, B-02, C-01: read service layer)
│   └── debate/
│       ├── state.py                    (C-01: Queue subscribe + refcount pin/unpin)
│       └── loop.py                     (C-01: emit в queue + JSONL spool)
├── Docs/
│   └── web-ui-architecture.md          (A-00: live state, threat model, SSE contract)
├── tests/
│   ├── test_web_routes.py              (D-01)
│   ├── test_web_sse.py                 (D-01: ASGITransport pattern)
│   ├── test_web_security.py            (D-01: XSS injection, host-allowlist, CSP)
│   └── test_smoke_it009.py             (D-01)
├── README.md                           (D-02: optional UI section + security notes)
├── CHANGELOG.md                        (D-02)
└── pyproject.toml                      (B-01: optional-deps + bump to 0.9.0)
```

---

## MVP Scope

- A-00 spike зафиксировал live data flow, threat model, SSE contract, read service, SQLite concurrency (до старта кодинга)
- `consult-mcp web` запускает FastAPI на 127.0.0.1:5555
- Полный security stack: cookie auth, host-allowlist, CSP, no-referrer, bleach XSS sanitization
- List page с keyset pagination + filters (date/agent/state)
- Detail page рендерит transcript через `markdown-it-py(html=False) + bleach.clean`
- SSE live tail с push model, monotonic seq, Last-Event-ID reconnect, heartbeat
- Default `pip install consult-mcp` НЕ требует fastapi
- Friendly missing-extra error
- README отдельная секция «Optional Web UI» + раздел «Security model»

## Полная версия (после MVP)

- Возможный возврат TUI как отдельная итерация (если будет pull от пользователей)
- Authentication (если кто-то захочет хостить за nginx)
- Full-text search по transcript content
- Export buttons (markdown / HTML / PDF) прямо из detail page
- Bookmark/favorite debates
- Comparison view: 2 debates side-by-side
- Dark/light theme toggle
- Mobile-responsive layout
- Native obsidian plugin
