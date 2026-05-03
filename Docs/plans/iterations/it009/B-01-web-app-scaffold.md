---
title: "B-01: FastAPI app scaffold + security hardening + optional dep"
task_id: "B-01"
block: "B — Web UI core"
iteration: "IT-009"
status: pending
priority: Must
assignee: "programmer"
depends_on: [A-00]
blocks: [B-02]
estimated_size: M
date_created: "2026-05-03"
date_completed: ""
tags:
  - it009
  - web
  - security
---

# B-01: FastAPI app scaffold + security hardening

> Блок: [[it009-web-ui#Блок B Web UI core|B — Web UI core]]

> **Версия 1.1 (2026-05-03):** добавлен полный security hardening после ревью совета. Estimated_size повышен с S до M. Зависимость от A-00 (architecture spike) — все mitigations берутся из `Docs/web-ui-architecture.md`.

## Описание

`src/consult_mcp/web/` модуль + subcommand `consult-mcp web --port 5555`. FastAPI app, uvicorn launcher, **полный security stack** из threat model A-00:

1. **Host-header allowlist middleware** (anti-DNS-rebinding)
2. **Cookie-based session auth** (token в URL только на /auth → cookie + redirect)
3. **CSP / Referrer-Policy headers**
4. **Hardcoded 127.0.0.1 bind**, `--host` требует `--i-know-what-im-doing` flag
5. **Friendly missing-extra error**

## Acceptance Criteria

### Module structure

- [ ] Файл `src/consult_mcp/web/__init__.py` создан
- [ ] Файл `src/consult_mcp/web/app.py` содержит `create_app()` factory + `run_web(port, host="127.0.0.1")` entry
- [ ] Файл `src/consult_mcp/web/security.py` — все security middleware и dependencies
- [ ] `pyproject.toml`: `[project.optional-dependencies] web = ["fastapi>=0.100", "uvicorn>=0.20", "jinja2>=3.0", "bleach>=6.0", "markdown-it-py>=3.0"]` (bleach + md для XSS-safe rendering в B-03)

### Subcommand & host binding

- [ ] `consult-mcp web --port 5555` запускает uvicorn на 127.0.0.1:5555 (default)
- [ ] Default port 5555 (env override `CONSULT_MCP_WEB_PORT`)
- [ ] `--host <other>` параметр **запрещён** без `--i-know-what-im-doing` flag → exit 2 с loud red warning «Binding to non-loopback exposes archive to LAN»
- [ ] Без `[web]` deps: `consult-mcp web` → exit 2 с message «'web' subcommand requires the [web] extra. Install with: pip install consult-mcp[web]» (try/except ImportError на верхнем уровне subcommand)

### Authentication

- [ ] При старте генерируется token = `secrets.token_urlsafe(32)` (≥256 bits), печатается в stderr **один раз** с full URL `http://127.0.0.1:5555/auth?token=<token>`
- [ ] Route `GET /auth?token=<t>` валидирует через `secrets.compare_digest`. На success → set `HttpOnly; SameSite=Strict; Path=/` cookie `consult_session=<t>` + 302 redirect на `/` (token из URL не остаётся в истории)
- [ ] Все защищённые routes (всё кроме `/auth`, `/healthz`) используют dependency `require_session_cookie` — 401 Unauthorized без cookie
- [ ] Cookie compare — `secrets.compare_digest`, не string ==

### Anti-DNS-rebinding

- [ ] Middleware `host_header_allowlist`: если `request.headers.get("host")` НЕ в `{"127.0.0.1:<port>", "localhost:<port>", "[::1]:<port>"}` → 421 Misdirected Request с body «Host header rejected»
- [ ] Middleware применяется ДО auth check (отбивает раньше)

### Security headers

- [ ] Глобальные response headers (middleware):
  - `Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'`
  - `Referrer-Policy: no-referrer`
  - `X-Frame-Options: DENY`
  - `X-Content-Type-Options: nosniff`
- [ ] CSP nonce для inline JS на detail page (если будет inline) или через external file

### Endpoints scaffold

- [ ] `GET /healthz` — всегда public, returns `{"ok": true, "version": __version__}`
- [ ] `GET /auth?token=<t>` — проверка + cookie + redirect
- [ ] `GET /` — protected, returns placeholder HTML «list page coming in B-02»

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/web/__init__.py |
| Создать  | src/consult_mcp/web/app.py |
| Создать  | src/consult_mcp/web/security.py |
| Изменить | src/consult_mcp/server.py (web subparser, missing-extra wrap) |
| Изменить | pyproject.toml |

## Проверка

1. `pip install -e ".[web]"` → `consult-mcp web` стартует, печатает `/auth?token=...` URL
2. `curl http://127.0.0.1:5555/healthz` → 200 ok (без auth, без cookie)
3. `curl http://127.0.0.1:5555/` → 401 (без cookie)
4. `curl -i http://127.0.0.1:5555/auth?token=<from_stderr>` → 302 + `Set-Cookie: consult_session=...; HttpOnly; SameSite=Strict`
5. `curl -H "Host: evil.com" http://127.0.0.1:5555/healthz` → 421 Misdirected Request (DNS rebinding mitigation)
6. `curl -i http://127.0.0.1:5555/healthz` headers содержат CSP, Referrer-Policy, X-Frame-Options, X-Content-Type-Options
7. Без `[web]`: `consult-mcp web` → friendly stderr message + exit 2
8. `consult-mcp web --host 0.0.0.0` (без `--i-know-what-im-doing`) → exit 2 с warning
