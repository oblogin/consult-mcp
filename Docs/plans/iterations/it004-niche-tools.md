---
title: "IT-004: Niche tools — planner, diff_review, apilookup"
iteration_id: "IT-004"
version: "1.0"
status: done
date_created: "2026-05-03"
date_completed: "2026-05-03"
author: "claude"
estimated_effort: "3-5 days (~7 atomic tasks)"
depends_on: [IT-001, IT-002]
tags:
  - plan
  - iteration
  - niche
  - consult-mcp
---

# IT-004: Niche tools

## Контекст

**Что есть сейчас:**
- IT-001: agents/personas/server, `consult`, `consult_parallel`
- IT-002: `codereview`, `consensus`, `challenge`, `implement` + `_common.py` хелперы
- IT-003 (опционально): `debate_*`, `council`, archive
- 6 personas (default, architect, reviewer, researcher, coder, skeptic)

**Чего НЕ существует:**
- Tool который декомпозирует проблему в structured task list (planner)
- Tool который анализирует git diff (raw text или ref) на регрессии и риски (diff_review)
- Tool который заставляет агента вытянуть актуальную документацию по библиотеке/SDK (apilookup)
- Persona "planner" со специфическим JSON-output-инструкциями

**Цель:**
По завершении IT-004 у пользователя есть 3 узких но полезных тула. `planner(agent, problem, depth)` возвращает structured task tree с зависимостями. `diff_review(agents, diff_text|git_ref)` фокусирует review на git diff — risks, regressions, не general findings. `apilookup(query, agent="gemini")` использует встроенный web search Gemini для актуальной документации (избегает stale training data). Все три — тонкие обёртки над `consult` с правильной persona и prompt-фреймингом.

---

## Принятые решения

| # | Вопрос | Решение |
|---|--------|---------|
| 1 | planner output format | Strict JSON request — persona "planner" инструктирует возвращать `{tasks: [{id, title, depends_on, estimated_size}]}`. Parse fail → return raw + warning |
| 2 | planner depth parameter | `depth in {"flat","tree"}` — flat выдаёт линейный список, tree выдаёт depends_on graph. Default "tree" |
| 3 | diff_review input | Принимаем либо `diff_text` (raw), либо `git_ref` (например "HEAD~3..HEAD"). Mutually exclusive |
| 4 | diff_review без git зависимостей | Если только `diff_text` — git не нужен. Если `git_ref` — требуем git в PATH и `cwd` параметр (где запускать git diff) |
| 5 | apilookup default agent | Gemini — у него `--yolo` включает web search. Можно override на claude (с web tool через Anthropic) или codex |
| 6 | apilookup persona | Новая persona "researcher_current" (или дополним existing "researcher") с инструкцией "use current year docs, cite sources" |
| 7 | Versioning | Bump к `0.4.0` |

---

## Обзор блоков

| Блок | Название | Задач | Зависит от | Исполнитель |
|------|----------|:-----:|------------|-------------|
| A    | planner | 2 | IT-002 | programmer |
| B    | diff_review | 2 | IT-002 | programmer |
| C    | apilookup | 1 | IT-002 | programmer |
| D    | Tests & docs | 2 | A, B, C | programmer |
| **Итого** | | **7** | | |

---

## Блок A: planner

| Задача | Название | Размер | Зависит от | Блокирует |
|--------|----------|:------:|------------|-----------|
| [A-01](./it004/A-01-planner-persona.md) | planner persona | XS | -- | A-02 |
| [A-02](./it004/A-02-planner-tool.md) | planner tool | M | A-01 | D-01 |

---

## Блок B: diff_review

| Задача | Название | Размер | Зависит от | Блокирует |
|--------|----------|:------:|------------|-----------|
| [B-01](./it004/B-01-git-diff-loader.md) | git diff loader helper | S | -- | B-02 |
| [B-02](./it004/B-02-diff-review-tool.md) | diff_review tool | M | B-01 | D-01 |

---

## Блок C: apilookup

| Задача | Название | Размер | Зависит от | Блокирует |
|--------|----------|:------:|------------|-----------|
| [C-01](./it004/C-01-apilookup-tool.md) | apilookup tool + researcher_current persona | S | -- | D-01 |

---

## Блок D: Tests & docs

| Задача | Название | Размер | Зависит от | Блокирует |
|--------|----------|:------:|------------|-----------|
| [D-01](./it004/D-01-tests.md) | Smoke tests | S | A-02, B-02, C-01 | D-02 |
| [D-02](./it004/D-02-docs.md) | README + CHANGELOG | S | D-01 | -- |

---

## Граф зависимостей

```
A-01 ── A-02 ──┐
               │
B-01 ── B-02 ──┼── D-01 ── D-02
               │
       C-01 ───┘
```

---

## Затронутые файлы

```
C:/Users/oblog/.consult-mcp/
├── src/consult_mcp/
│   ├── tools/
│   │   ├── planner.py                  (A-02)
│   │   ├── diff_review.py              (B-02)
│   │   └── apilookup.py                (C-01)
│   ├── personas/
│   │   ├── planner.md                  (A-01)
│   │   └── researcher_current.md       (C-01)
│   └── utils/
│       └── git_loader.py               (B-01)
├── tests/
│   └── test_smoke_it004.py             (D-01)
├── README.md                           (D-02)
├── CHANGELOG.md                        (D-02)
└── pyproject.toml                      (A-02: bump to 0.4.0)
```

---

## MVP Scope

- `planner(agent="claude", problem="Build inventory system in UE")` возвращает `{tasks: [...]}` с 5-15 атомарными tasks с depends_on
- `diff_review(agents=["codex","gemini"], diff_text="<unified diff>")` возвращает per-agent risk findings
- `diff_review(agents=["claude"], git_ref="HEAD~2..HEAD", cwd="F:/test-repo")` работает идентично с raw diff
- `apilookup(query="What's the current Anthropic SDK version and breaking changes?")` через Gemini → ответ с актуальными датами (2026), цитатами источников
- Все 3 тула отдают `status="success"` или `status="error"` consistent с другими тулами
- README обновлён, CHANGELOG entry для 0.4.0

## Полная версия (после MVP)

- Расширение personas — пользовательский каталог growing с PR / community contributions
- Web UI / dashboard объединяющий все debates, archives, replay
- Streaming progress notifications
- Возможный split на отдельные плагины: `consult-mcp-debate`, `consult-mcp-tools` для модульности
