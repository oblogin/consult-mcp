---
title: "IT-002: Specialized tools — codereview, consensus, challenge, implement"
iteration_id: "IT-002"
version: "1.0"
status: done
date_created: "2026-05-03"
date_completed: "2026-05-03"
author: "claude"
estimated_effort: "1-2 weeks (~11 atomic tasks)"
depends_on: [IT-001]
tags:
  - plan
  - iteration
  - specialized
  - consult-mcp
---

# IT-002: Specialized tools

## Контекст

**Что есть сейчас:**
- IT-001 завершён: pyproject + agents + personas + два MCP-tools (`consult`, `consult_parallel`) работают
- `AgentRegistry` поддерживает claude/codex/gemini, JSON конфиги в `src/consult_mcp/conf/`
- `PersonaRegistry` загружает 5 built-in personas + user override из `~/.consult-mcp/personas/`
- FastMCP сервер запускается через `uvx --from git+...`, smoke-тесты для трёх CLI прошли
- Persona `reviewer` с инструкциями возвращать severity-tagged findings уже существует

**Чего НЕ существует:**
- Тулзов которые **читают файлы** перед отправкой агенту (consult работает только с inline prompt'ом)
- Тулзов которые **позволяют агенту мутировать файлы** в working directory
- Парсера structured findings из ответа агента (markdown секции → JSON)
- Stance-механики для consensus-style multi-agent voting
- Anti-sycophancy persona "skeptic" и тула `challenge`
- Захвата git diff после CLI-инвокации для traceback что агент изменил

**Цель:**
По завершении IT-002 пользователь получает 4 новых MCP-tool: `codereview` (читает файлы → отдаёт N агентам с persona reviewer → возвращает structured findings), `consensus` (multi-agent verdict с опциональным stance assignment), `challenge` (anti-sycophancy single-agent), `implement` (мутирующая делегация — Codex или Claude в `--full-auto` режиме изменяет файлы в base_path, возвращается diff). Это покрывает оба пользовательских сценария: cross-review реализованной фичи и handoff Claude→Codex с последующим cross-review.

---

## Принятые решения

| # | Вопрос | Решение |
|---|--------|---------|
| 1 | Парсинг findings из ответа агента | Strict JSON request — persona reviewer инструктирует возвращать JSON с findings[], парсим строго; на parse error fallback на raw text + log warning |
| 2 | Размер файлов в `codereview` | Hard limit 100 KB на файл, total 500 KB на вызов. Превышение → error до запуска CLI (предсказуемые токены) |
| 3 | Stance values для consensus | Закрытое множество: `for`, `against`, `neutral`. Free-form позже если потребуется |
| 4 | `implement` — изоляция working dir | `cwd=base_path` + readonly check на pyproject/git; никаких other-dir guarantees (CLI сама даёт permission flow) |
| 5 | Diff capture | Два режима: (a) если `base_path` — git repo → полный unified diff через `git diff`; (b) если без git → fallback на file-mtime tracking (snapshot всех файлов до+после, сравнение). Mode выбирается автоматически. Без git — нет полного diff text, но есть список изменённых файлов |
| 6 | `challenge` без persona override | Persona всегда "skeptic" (хардкод), нельзя override — иначе теряет смысл |
| 7 | Reusability — внутренние helpers | Все 4 тула используют общий `_load_files_into_prompt()` и `_run_with_persona()` хелперы из tools/_common.py |
| 8 | Versioning | Bump `version` to `0.2.0` (semver MINOR — backwards compatible additions) |

---

## Обзор блоков

| Блок | Название | Задач | Зависит от | Исполнитель |
|------|----------|:-----:|------------|-------------|
| A    | codereview tool | 3 | IT-001 | programmer |
| B    | consensus + challenge | 3 | A | programmer |
| C    | implement tool | 3 | A | programmer |
| D    | Tests & docs | 2 | A, B, C | programmer |
| **Итого** | | **11** | | |

---

## Блок A: codereview tool

Самый востребованный из 4 (community-validated — 7/10 reference projects). Читает файлы → отдаёт N агентам с persona reviewer → возвращает structured findings. Здесь же общие хелперы `_common.py` которыми пользуются consensus/challenge/implement.

| Задача | Название | Размер | Зависит от | Блокирует |
|--------|----------|:------:|------------|-----------|
| [A-01](./it002/A-01-common-helpers.md) | Common helpers (_common.py) | S | -- | A-02, A-03, B-01, B-02, C-02 |
| [A-02](./it002/A-02-codereview-tool.md) | codereview tool | M | A-01 | A-03, D-01 |
| [A-03](./it002/A-03-findings-parser.md) | Structured findings parser | S | A-01, A-02 | D-01 |

---

## Блок B: consensus + challenge

Два близких по архитектуре тула: оба — fan-out с post-processing. Consensus добавляет stance assignment, challenge — anti-sycophancy persona и single-agent режим.

| Задача | Название | Размер | Зависит от | Блокирует |
|--------|----------|:------:|------------|-----------|
| [B-01](./it002/B-01-consensus-tool.md) | consensus tool | M | A-01 | D-01 |
| [B-02](./it002/B-02-challenge-tool.md) | challenge tool | S | A-01, B-03 | D-01 |
| [B-03](./it002/B-03-skeptic-persona.md) | skeptic persona | XS | -- | B-02 |

---

## Блок C: implement tool

Качественно отличается от других — агент мутирует файлы. Нужна работа с git для capture diff'а и careful argument-passing для разрешения file-edit прав в CLI.

| Задача | Название | Размер | Зависит от | Блокирует |
|--------|----------|:------:|------------|-----------|
| [C-01](./it002/C-01-mutating-runner.md) | Mutating runner extension | M | A-01 | C-02 |
| [C-02](./it002/C-02-implement-tool.md) | implement tool | M | C-01 | C-03, D-01 |
| [C-03](./it002/C-03-diff-capture.md) | Git diff capture | S | C-02 | D-01 |

---

## Блок D: Tests & docs

Smoke-тесты на новые тулзы (как в IT-001/E-01) + обновление README с примерами использования.

| Задача | Название | Размер | Зависит от | Блокирует |
|--------|----------|:------:|------------|-----------|
| [D-01](./it002/D-01-smoke-tests.md) | Smoke tests for new tools | S | A-02, A-03, B-01, B-02, C-02, C-03 | D-02 |
| [D-02](./it002/D-02-readme-updates.md) | README updates | S | D-01 | -- |

---

## Граф зависимостей

```
A-01 ──┬── A-02 ── A-03 ──┐
       │                  │
       ├── B-01 ──────────┤
       │                  ├── D-01 ── D-02
       ├── B-02 ──────────┤
       │                  │
B-03 ──┘                  │
                          │
A-01 ──── C-01 ── C-02 ── C-03 ──────┘
```

---

## Затронутые файлы

```
C:/Users/oblog/.consult-mcp/
├── src/consult_mcp/
│   ├── tools/
│   │   ├── _common.py                          (A-01)
│   │   ├── codereview.py                       (A-02, A-03)
│   │   ├── consensus.py                        (B-01)
│   │   ├── challenge.py                        (B-02)
│   │   └── implement.py                        (C-02, C-03)
│   ├── agents/
│   │   └── base.py                             (C-01: extend with mutation flag)
│   ├── personas/
│   │   └── skeptic.md                          (B-03)
│   └── utils/
│       └── git_diff.py                         (C-03)
├── tests/
│   └── test_smoke_it002.py                     (D-01)
├── README.md                                   (D-02)
└── pyproject.toml                              (A-01: bump to 0.2.0)
```

---

## MVP Scope

- `codereview(agents=["claude","codex","gemini"], files=["src/foo.py"], focus="security")` возвращает массив structured findings от 3 агентов
- `consensus(agents=[...], question="...", stances=["for","against","neutral"])` возвращает по одному verdict от каждого агента + synthesis
- `challenge(agent="claude", claim="...")` возвращает контр-аргументы и слабые места заявления
- `implement(agent="codex", plan="...", base_path="F:/test-repo")` запускает Codex который изменяет файлы в репо, возвращает diff и список mod files
- Все 4 тула отдают `status="success"` или `status="error"` с понятным `error.type`
- README содержит работающие примеры всех 4 тулзов с реальным выводом

## Полная версия (после MVP)

- IT-003: async debate, council, persistence в SQLite
- IT-004: planner, diff_review, apilookup
- Streaming поддержка для длинных `implement` invocations
- Multi-file findings deduplication в `codereview` (если 3 агента нашли одну и ту же проблему — мерджить)
