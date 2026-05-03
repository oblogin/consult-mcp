---
title: "IT-010: Composite delegate_implementation — plan→implement→review в одном тулзе"
iteration_id: "IT-010"
version: "1.1"
status: done
date_created: "2026-05-03"
date_completed: "2026-05-03"
author: "claude"
estimated_effort: "3-4 days (~6 atomic tasks)"
depends_on: [IT-002, IT-004]
tags:
  - plan
  - iteration
  - composite
  - consult-mcp
---

# IT-010: Composite delegate_implementation

> **Версия 1.1 (2026-05-03):** добавлены: A-00 contract audit (BLOCKER из ревью), codereview fallback в pseudocode, parse_error guard, status taxonomy (success/partial_success/partial_error/error), fix mutable default reviewer_agents, extract_review_payload helper, поднят минимум B-01 до 10 тестов, B-02 переведён в slow/non-PR-gate. Estimated effort 2-3д → 3-4д.

## Контекст

**Что есть сейчас:**
- IT-002 дал три отдельных инструмента: `planner` (декомпозиция), `implement` (запись кода с mutation rights), `codereview` / `diff_review` (проверка результата).
- Use-case 2 из MVP («Claude planner → Codex implementer → Claude+Gemini reviewers») реализуется как **3 ручных вызова MCP**, что требует от primary agent состыковки артефактов между вызовами.
- `implement` имеет 600s default timeout — для нетривиальных рефакторингов часто мало.

**Чего НЕ существует:**
- Тула, который оркестрирует всю цепочку plan→implement→review одним вызовом.
- Структурированного транзита артефактов: вывод planner'а сейчас не подаётся напрямую в `implement` — primary должен сам отрендерить task list в plan-text.
- Явной обработки промежуточных ошибок в цепочке (если planner упал — не запускаем implement; если implement упал — прогоняем review только по partial diff).

**Цель:**
По завершении IT-010 у пользователя есть один MCP-тул `delegate_implementation(task, base_path, planner=, implementer=, reviewers=[...])`, который последовательно выполняет три стадии и возвращает структурированный артефакт `{plan, implementation, reviews}`. Каждая стадия имеет независимый timeout (plan ≤ 120s, implement ≤ 1800s, review ≤ 120s per reviewer). При сбое промежуточной стадии возвращаем partial result с явным `stage_failed`. Это композиция существующих тулов — никакого нового транспорта, никакого ACP.

---

## Принятые решения

| # | Вопрос | Решение |
|---|--------|---------|
| 1 | Где живёт код | `src/consult_mcp/tools/delegate_implementation.py` — композиция, импортирует функции из существующих тулов через их публичные `*_impl` хелперы. Никакой логики самого LLM-вызова |
| 2 | Как передаётся plan между planner и implement | Planner возвращает structured `{tasks: [...]}` → composite сам рендерит его в markdown plan-text для `implement` (детерминированный formatter, без LLM в середине) |
| 3 | Поведение при failure planner | Stop. Возврат `{status: "error", stage_failed: "plan", plan_error: ...}`. Implement и review не запускаются |
| 4 | Поведение при failure implement | Запускаем review всё равно по `partial_diff` (если есть). Возврат `{plan: ok, implementation: error, reviews: ...}` |
| 5 | Поведение при failure review | Не блокирует общий success. Per-reviewer error фиксируется в `reviews[name].error` |
| 6 | Reviewers режим | Параллельный fan-out через `_common.run_parallel_with_prompts` (как `consult_parallel`). Default `["claude", "gemini"]` (исключаем самого implementer'а из ревью) |
| 7 | Какой reviewer-tool используется внутри | `diff_review` (если diff доступен) — фокус на риски и регрессии. Если diff пустой (mtime mode без файлов) — fallback на `codereview` от тех же файлов |
| 8 | Timeout overrides | Параметры `plan_timeout`, `implement_timeout`, `review_timeout` — все секунды, дефолты `120 / 1800 / 120` |
| 9 | Mutation guard | `delegate_implementation` сам **не** вызывает CLI напрямую — mutation activates только в стадии implement через существующий `implement` тул со всеми его проверками `CONSULT_MCP_ALLOWED_BASE` |
| 10 | Versioning | Bump к `0.5.0` (новый MCP tool — semver minor) |

---

## Обзор блоков

| Блок | Название | Задач | Зависит от | Исполнитель |
|------|----------|:-----:|------------|-------------|
| A    | Композитный тул | 3 | IT-002, IT-004 | programmer |
| B    | Tests & docs | 3 | A | programmer |
| **Итого** | | **6** | | |

---

## Блок A: Композитный тул

| Задача | Название | Размер | Зависит от | Блокирует |
|--------|----------|:------:|------------|-----------|
| [A-00](./it010/A-00-contract-audit.md) | Contract audit & freeze для существующих *_impl | XS | -- | A-01, A-02 |
| [A-01](./it010/A-01-plan-renderer.md) | plan-tree → markdown renderer | XS | A-00 | A-02 |
| [A-02](./it010/A-02-delegate-implementation-tool.md) | delegate_implementation tool | M | A-00, A-01 | B-01 |

---

## Блок B: Tests & docs

| Задача | Название | Размер | Зависит от | Блокирует |
|--------|----------|:------:|------------|-----------|
| [B-01](./it010/B-01-unit-tests.md) | Unit tests с mocked sub-tools | S | A-02 | B-02 |
| [B-02](./it010/B-02-smoke-test.md) | Smoke test (реальные CLI на маленьком task) | S | A-02 | B-03 |
| [B-03](./it010/B-03-docs.md) | README + CHANGELOG entry | S | B-01, B-02 | -- |

---

## Граф зависимостей

```
A-00 ── A-01 ── A-02 ──┬── B-01 ──┐
                       │          ├── B-03
                       └── B-02 ──┘
```

---

## Затронутые файлы

```
C:/Users/oblog/.consult-mcp/
├── src/consult_mcp/
│   ├── tools/
│   │   ├── delegate_implementation.py     (A-02)
│   │   ├── _plan_renderer.py              (A-01)
│   │   └── __init__.py                    (A-02: re-export)
├── tests/
│   ├── test_tool_delegate_implementation.py    (B-01)
│   └── test_smoke_delegate_implementation.py   (B-02)
├── README.md                              (B-03)
├── CHANGELOG.md                           (B-03)
└── pyproject.toml                         (A-02: bump to 0.5.0)
```

---

## MVP Scope

- `delegate_implementation(task="Add /healthz endpoint to FastAPI app", base_path="/abs/repo")` запускает Claude (planner) → Codex (implementer, mutation) → Claude+Gemini (parallel reviewers).
- Возврат содержит:
  - `plan.tasks: [{id, title, depends_on, estimated_size}, ...]`
  - `implementation.response`, `implementation.diff` (unified text если git), `implementation.files_modified`
  - `reviews.<reviewer_name> = {findings, agent, status}` per-reviewer
  - `metadata.duration_seconds_per_stage = {plan, implement, review}`
- Failures обрабатываются через `stage_failed` маркер, partial results всегда возвращаются.
- Никаких новых зависимостей: чистая композиция.
- README раздел «Workflows → Plan→Implement→Review one-shot» с примером.

## Полная версия (после MVP)

- Streaming progress notifications per-stage (попадает в IT-008).
- Адаптивный re-planning: если implementer ошибся, automatic re-call planner с error context (отдельная итерация).
- Multi-implementer race (запустить 2 implementers, выбрать лучший diff) — opt-in.
- Persistent sessions для planner↔implementer диалога — см. backlog IT-011.
