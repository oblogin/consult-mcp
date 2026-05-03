---
title: "IT-001: MVP — generic consult + parallel fan-out + personas"
iteration_id: "IT-001"
version: "1.0"
status: done
date_created: "2026-05-03"
date_completed: "2026-05-03"
author: "claude"
estimated_effort: "1-1.5 weeks (~14 atomic tasks)"
depends_on: []
tags:
  - plan
  - iteration
  - mvp
  - consult-mcp
---

# IT-001: MVP — generic consult + parallel fan-out + personas

## Контекст

**Что есть сейчас:**
- Свежий git-репозиторий `C:\Users\oblog\.consult-mcp` (только `.git`)
- Установлен Python 3.13 (`C:\Users\oblog\AppData\Local\Programs\Python\Python313`)
- Доступен `uv` как инструмент Python-distribution (используется в `uvx`)
- Локально установлены три target CLI: `claude` (Claude Code), `codex` (OpenAI), `gemini` (Google)
- Изучены reference проекты: `pal-mcp-server` (clink module), `multi_mcp` (debate pattern), `zen-mcp-server` (10.4k stars, ту же архитектуру что pal-mcp)
- Reference копии лежат в `C:\Users\oblog\dev\consult-mcp-research\`

**Чего НЕ существует:**
- MCP-сервер `consult-mcp` ни в каком виде
- Python-пакет с `pyproject.toml`
- Wrapper-классы для CLI subprocess (`BaseCLIAgent` + per-CLI subclasses)
- JSON-конфигурация CLI клиентов
- Persona-система (markdown файлы с system prompts)
- Реализация MCP-tools (`consult`, `consult_parallel`)
- Документация и distribution через uvx

**Цель:**
По завершении IT-001 пользователь может добавить строку в `.mcp.json` (`uvx --from git+... consult-mcp`) и из Claude Code вызывать два инструмента: `consult` (одного агента — claude/codex/gemini — с заданной persona и промптом, возвращает текст) и `consult_parallel` (одну задачу N агентам параллельно, возвращает per-agent ответы). Persona-система загружает markdown-файлы из встроенного каталога и из `~/.consult-mcp/personas/`. Готов фундамент для следующих фаз (специализированные тулзы, debate, council).

---

## Принятые решения

| # | Вопрос | Решение |
|---|--------|---------|
| 1 | Язык реализации | Python 3.10+ — community standard для CLI-orchestration MCP, FastMCP де-факто фреймворк |
| 2 | Передача prompt в CLI | Через stdin (`process.communicate(prompt.encode())`) — избавляет от shell escape проблем, поддерживает большие промпты |
| 3 | Формат persona | Markdown с YAML frontmatter — единый стиль с Claude Code skills/agents, удобен для редактирования |
| 4 | CLI registry | JSON конфиги (`conf/*.json`) с built-in defaults + override через `~/.consult-mcp/agents/` |
| 5 | Distribution | `uvx --from git+...` на старте, PyPI после первого стабильного релиза |
| 6 | Default timeout | 120 секунд на одно CLI invocation, настраивается через arg `timeout` или JSON config |
| 7 | Поведение при partial failure в `consult_parallel` | Не fail-fast — возвращаем массив с per-agent `{status, content?, error?}`, общий результат `success` если есть хотя бы один ответ |
| 8 | Streaming в MVP | Нет — возвращаем полный текст в конце вызова. Streaming откладывается на отдельную итерацию |
| 9 | Working directory CLI | По умолчанию = `cwd` MCP-сервера. Для модифицирующих агентов будем использовать override в Phase 2 |
| 10 | Versioning | semver, начинаем с `0.1.0` (pre-release до первого PyPI publish) |

---

## Обзор блоков

| Блок | Название | Задач | Зависит от | Исполнитель |
|------|----------|:-----:|------------|-------------|
| A    | Bootstrap & scaffolding | 2 | -- | programmer |
| B    | CLI agent core | 4 | A | programmer |
| C    | Persona system | 2 | A | programmer |
| D    | MCP tools | 3 | B, C | programmer |
| E    | Distribution & smoke | 2 | D | programmer |
| **Итого** | | **13** | | |

---

## Блок A: Bootstrap & scaffolding

Фундамент Python-пакета: структура каталогов, pyproject.toml для uvx-установки, минимальный entry-point. Без этого ничего не запустится локально для разработки.

| Задача | Название | Размер | Зависит от | Блокирует |
|--------|----------|:------:|------------|-----------|
| [A-01](./it001/A-01-project-scaffold.md) | Project scaffolding | S | -- | A-02, B-01, B-03, C-01, D-01 |
| [A-02](./it001/A-02-module-entrypoint.md) | Module entrypoint stub | XS | A-01 | D-01 |

---

## Блок B: CLI agent core

Async wrapper-слой над subprocess для трёх target CLI. Это ядро системы — всё остальное вызывает `BaseCLIAgent.run()`. Заимствуем паттерн `pal-mcp-server/clink/agents/base.py`, упрощаем под нашу узкую задачу.

| Задача | Название | Размер | Зависит от | Блокирует |
|--------|----------|:------:|------------|-----------|
| [B-01](./it001/B-01-base-cli-agent.md) | BaseCLIAgent + AgentOutput | M | A-01 | B-02, B-04, D-02 |
| [B-02](./it001/B-02-per-cli-agents.md) | Claude/Codex/Gemini agents | M | B-01 | B-04, D-02 |
| [B-03](./it001/B-03-builtin-cli-configs.md) | Built-in CLI configs (JSON) | S | A-01 | B-04 |
| [B-04](./it001/B-04-agent-registry.md) | Agent registry & overrides | S | B-02, B-03 | D-02, D-03 |

---

## Блок C: Persona system

Markdown-каталог system-промптов. Persona применяется как `--append-system-prompt` для Claude или префикс к промпту для Codex/Gemini (зависит от capabilities CLI). 5 built-in персон покрывают base use cases.

| Задача | Название | Размер | Зависит от | Блокирует |
|--------|----------|:------:|------------|-----------|
| [C-01](./it001/C-01-persona-loader.md) | Persona loader | S | A-01 | C-02, D-02 |
| [C-02](./it001/C-02-builtin-personas.md) | 5 built-in personas | M | C-01 | D-02 |

---

## Блок D: MCP tools

FastMCP сервер с двумя инструментами: `consult` (1→1) и `consult_parallel` (1→N). Тулзы — тонкие обёртки над `agent_registry.dispatch()` + persona resolution. Здесь же определяем JSON schemas и типы возвращаемых значений.

| Задача | Название | Размер | Зависит от | Блокирует |
|--------|----------|:------:|------------|-----------|
| [D-01](./it001/D-01-server-skeleton.md) | FastMCP server skeleton | S | A-01, A-02 | D-02, D-03 |
| [D-02](./it001/D-02-consult-tool.md) | `consult` tool | M | B-04, C-02, D-01 | E-01 |
| [D-03](./it001/D-03-consult-parallel-tool.md) | `consult_parallel` tool | M | B-04, C-02, D-01 | E-01 |

---

## Блок E: Distribution & smoke

Финальные штрихи: smoke-тесты что вызовы работают на real CLI, README с instruction по установке, пример `.mcp.json` для пользователя.

| Задача | Название | Размер | Зависит от | Блокирует |
|--------|----------|:------:|------------|-----------|
| [E-01](./it001/E-01-smoke-tests.md) | Smoke tests against real CLIs | S | D-02, D-03 | E-02 |
| [E-02](./it001/E-02-install-docs.md) | Install docs + .mcp.json example | S | E-01 | -- |

---

## Граф зависимостей

```
A-01 ──┬── A-02 ──────────────────────────┐
       │                                  │
       ├── B-01 ──── B-02 ──┐             │
       │                    ├── B-04 ──┐  │
       ├── B-03 ────────────┘          │  │
       │                               ├──┴── D-01 ──┬── D-02 ──┐
       │                               │             └── D-03 ──┤
       ├── C-01 ──── C-02 ─────────────┘                        ├── E-01 ── E-02
```

---

## Затронутые файлы

```
C:/Users/oblog/.consult-mcp/
├── pyproject.toml                              (A-01)
├── README.md                                   (A-01, E-02)
├── LICENSE                                     (A-01)
├── .gitignore                                  (A-01)
├── CLAUDE.md                                   (A-01)
├── src/consult_mcp/
│   ├── __init__.py                             (A-01)
│   ├── __main__.py                             (A-02)
│   ├── server.py                               (A-02, D-01, D-02, D-03)
│   ├── agents/
│   │   ├── __init__.py                         (B-01)
│   │   ├── base.py                             (B-01)
│   │   ├── claude.py                           (B-02)
│   │   ├── codex.py                            (B-02)
│   │   ├── gemini.py                           (B-02)
│   │   └── registry.py                         (B-04)
│   ├── conf/
│   │   ├── claude.json                         (B-03)
│   │   ├── codex.json                          (B-03)
│   │   └── gemini.json                         (B-03)
│   ├── personas/
│   │   ├── default.md                          (C-02)
│   │   ├── architect.md                        (C-02)
│   │   ├── reviewer.md                         (C-02)
│   │   ├── researcher.md                       (C-02)
│   │   ├── coder.md                            (C-02)
│   │   └── _loader.py                          (C-01)
│   └── tools/
│       ├── __init__.py                         (D-01)
│       ├── consult.py                          (D-02)
│       └── consult_parallel.py                 (D-03)
└── tests/
    └── test_smoke.py                           (E-01)
```

---

## MVP Scope

- Установка через `uvx --from git+https://github.com/<user>/consult-mcp.git consult-mcp` работает на чистой Windows-машине
- Регистрация в `.mcp.json` запускает сервер, FastMCP отдаёт список из 2 tools
- `consult(agent="gemini", prompt="What is 2+2?")` возвращает текст ответа Gemini
- `consult(agent="claude", prompt="...", persona="architect")` инжектирует system prompt из `personas/architect.md`
- `consult_parallel(agents=["claude","codex","gemini"], prompt="...")` возвращает три ответа за время самого медленного агента
- При timeout одного из агентов в `consult_parallel` остальные ответы возвращаются с `status="success"`, упавший — с `status="timeout"`
- Пользователь может положить свою persona в `~/.consult-mcp/personas/my_role.md` и она автоматически доступна

---

## Полная версия (после MVP)

- Phase 2 (IT-002): специализированные тулзы — `codereview`, `consensus` со stance, `challenge`, `implement` (мутирующая делегация)
- Phase 3 (IT-003): async debate — `debate_start/status/cancel`, `council` (3-stage из llm-council), SQLite persistence
- Phase 4 (IT-004): niche тулзы — `planner`, `precommit/diff_review`, `apilookup`
- Streaming responses (отдельная итерация)
- Web UI / dashboard для просмотра архива debates
- PyPI publication, automated releases через semantic-release
