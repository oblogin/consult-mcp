---
title: "IT-007: Starter community personas pack"
iteration_id: "IT-007"
version: "1.1"
status: done
date_created: "2026-05-03"
date_completed: "2026-05-03"
author: "claude"
estimated_effort: "4-5 hours (~5 atomic tasks)"
depends_on: [IT-001]
tags:
  - plan
  - iteration
  - personas
  - community
  - consult-mcp
---

# IT-007: Starter community personas pack

> **Версия 1.1 (2026-05-03):** scope урезан с 6 до 3 personas + добавлены задачи A-00 (persona-file contract) и B-01 (validation harness) после ревью совета (claude+codex+gemini). Старая версия 1.0 закрывала issue по форме, но создавала silent breakage. См. отдельные таски за деталями.

## Контекст

**Что есть сейчас:**
- IT-001/C-01 поддерживает user-override `~/.consult-mcp/personas/*.md`
- 8 встроенных personas (default, architect, reviewer, researcher, researcher_current, coder, skeptic, planner)
- Один demo: `examples/personas/security_reviewer.md`
- Парсер `_parse_persona_file` в `personas/__init__.py:65-92` берёт `body.strip()` как `system_prompt` — **HTML-комментарии попадают в prompt**
- Контракт persona-файла нигде не зафиксирован
- Нет CI-валидации community персон

**Чего НЕ существует:**
- Curated стартового набора готовых personas
- Документированного контракта persona-файла + reserved-name policy
- Validation harness для community pack
- README в `examples/personas/community/`

**Цель:**
По завершении IT-007 после клонирования repo пользователь видит **3 готовые community personas** (security_reviewer, perf_reviewer, regex_explainer) в `examples/personas/community/`. Каждая прошла manual test на claude+gemini (запись в `tested:` frontmatter field, не в HTML-комментарии). Validation harness гарантирует что любая будущая community persona соответствует контракту (schema, length, no HTML comments, name not in reserved list). README объясняет namespace policy и update policy.

---

## Принятые решения

| # | Вопрос | Решение |
|---|--------|---------|
| 1 | Bundle vs separate repo | Bundle в `examples/personas/community/`. Отделять в свой repo только когда > 15 personas |
| 2 | Auto-load в registry? | Нет — personas в `examples/` НЕ автоматически доступны. Пользователь явно копирует/симлинкует |
| 3 | Состав стартового пакета (1.1) | **3** universal personas: security_reviewer, perf_reviewer, regex_explainer. ml/sql/a11y отброшены — узкая аудитория или требуют tools которых нет |
| 4 | Test metadata storage (1.1) | YAML frontmatter поле `tested:` (multiline scalar). НЕ HTML-комментарий в body — он попадает в `system_prompt` |
| 5 | Контракт persona-файла (1.1) | Зафиксирован в `Docs/persona-file-contract.md` (создаётся в A-00). Включает required fields, error behavior, naming/length policy, reserved built-in names |
| 6 | Validation harness (1.1) | `scripts/validate_personas.py` + pytest tests (B-01). Валидирует schema/length/HTML-comment/name-collision. Hard-fail в CI. Manual quality test остаётся на этапе PR |
| 7 | Namespace policy (1.1) | Community names НЕ совпадают с built-in. Reserved list зафиксирован в A-00, enforced validator из B-01. User-dir override semantics — see main README (B-02) |
| 8 | Update policy (1.1) | `version:` field в frontmatter позволит будущему `persona doctor` тулу детектить устаревшие копии. В IT-007 — только записываем поле; команда `doctor` — backlog |
| 9 | Размер system_prompt | Hard limit 800 chars (community), ≤ 500 предпочтительно. Enforced validator |
| 10 | Versioning | Bump к `0.7.0` |

---

## Обзор блоков

| Блок | Название | Задач | Зависит от | Исполнитель |
|------|----------|:-----:|------------|-------------|
| A    | Personas + README | 3 | IT-001 | programmer |
| B    | Validation & docs | 2 | A | programmer |
| **Итого** | | **5** | | |

---

## Блок A: Personas + README

| Задача | Название | Размер | Зависит от | Блокирует |
|--------|----------|:------:|------------|-----------|
| [A-00](./it007/A-00-persona-contract.md) | Persona file contract spec | XS | -- | A-01, B-01 |
| [A-01](./it007/A-01-three-community-personas.md) | 3 community persona files | M | A-00 | A-02, B-01 |
| [A-02](./it007/A-02-community-readme.md) | examples/personas/community/README.md | S | A-01 | B-01 |

---

## Блок B: Validation & docs

| Задача | Название | Размер | Зависит от | Блокирует |
|--------|----------|:------:|------------|-----------|
| [B-01](./it007/B-01-validation-harness.md) | Persona validation harness (CI gate) | S | A-00, A-01 | B-02 |
| [B-02](./it007/B-02-main-readme-update.md) | Update main README + CHANGELOG | XS | B-01 | -- |

---

## Граф зависимостей

```
A-00 ──┬── A-01 ── A-02 ──┐
       │                  ├── B-01 ── B-02
       └──────────────────┘
```

---

## Затронутые файлы

```
C:/Users/oblog/.consult-mcp/
├── examples/personas/community/
│   ├── README.md                       (A-02)
│   ├── security_reviewer.md            (A-01: refresh existing demo)
│   ├── perf_reviewer.md                (A-01)
│   └── regex_explainer.md              (A-01)
├── Docs/
│   └── persona-file-contract.md        (A-00)
├── scripts/
│   └── validate_personas.py            (B-01)
├── tests/
│   └── test_community_personas.py      (B-01)
├── README.md                           (B-02: link to community pack + namespace policy)
├── CHANGELOG.md                        (B-02)
└── pyproject.toml                      (B-02: bump to 0.7.0)
```

---

## MVP Scope

- 3 community personas в `examples/personas/community/` готовы к копированию, test metadata в `tested:` frontmatter (не HTML-комментарии)
- Validation harness `scripts/validate_personas.py` гарантирует schema compliance + reserved-name + length + no-HTML-comments
- pytest tests для harness прогоняются в CI
- `Docs/persona-file-contract.md` — single source of truth для формата
- README в community/ описывает каждую + install snippet + namespace policy + update policy
- Main README ссылается на community pack и contract
- CHANGELOG entry для 0.7.0

## Полная версия (после MVP)

- Specialist pack: accessibility_reviewer, sql_optimizer, ml_papers_researcher (последняя — только если появится web/ArXiv tool)
- CLI subcommand `consult-mcp personas list/show/install` (отдельная итерация)
- `consult-mcp persona doctor` — сравнивает локальные копии community с bundled, предупреждает об устаревших
- Community-сайт с searchable каталогом
- Auto-quality-test harness в CI (запускает реальные CLI на canonical prompts с structured assertions)
- Game-dev specific pack (UE blueprint advisor, gameplay designer)
