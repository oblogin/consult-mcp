---
title: "A-00: Зафиксировать контракт persona-файла + test metadata вне body"
task_id: "A-00"
block: "A — Personas + README"
iteration: "IT-007"
status: done
priority: Must
assignee: "programmer"
depends_on: []
blocks: [A-01, B-01]
estimated_size: XS
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it007
  - contracts
---

# A-00: Persona file contract

> Блок: [[it007-community-personas#Блок A Personas + README|A — Personas + README]]

## Описание

**Зачем добавлено:** ревью совета (claude+codex+gemini, 2026-05-03) выделило два BLOCKER'а: (1) контракт persona-файла нигде не зафиксирован, и (2) тестовая запись в HTML-комментарии **попадёт в `system_prompt`**, потому что `_parse_persona_file` делает `body.strip()` и не вырезает HTML comments. Без исправления community personas будут писаться вслепую и засорят prompt.

Этот таск:
1. Документирует фактический контракт `_parse_persona_file` (то, как он реально работает в v0.4.0 — мы НЕ меняем парсер, только документируем).
2. Решает где хранить test metadata так, чтобы НЕ попадало в `system_prompt`.

## Acceptance Criteria

- [ ] Файл `Docs/persona-file-contract.md` создан и содержит:
  - **Required frontmatter fields:** `name: str (non-empty)`, `description: str (non-empty)`
  - **Optional frontmatter fields:** `version: str` (для re-sync awareness, см. ниже), `source_sha: str` (опционально, заполняется release tooling)
  - **Body:** всё после закрывающего `---` фронтматтера; парсер делает `body.strip()`. **Любой текст в body — включая HTML comments — попадёт в `system_prompt`.**
  - **Поведение при ошибках** (фактическое из `personas/__init__.py:65-92`):
    - missing/unterminated frontmatter → skip с warning
    - invalid YAML → skip с warning
    - missing `name`/`description` или non-string → skip с warning
    - empty body после `.strip()` → skip с warning
    - persona не загружается, **но не падает регистр**
  - **User override semantics:** built-in загружается первым, user dir (`~/.consult-mcp/personas/`) — вторым, имя-коллизия → user wins (см. `PersonaRegistry._build`)
- [ ] **Test metadata policy:** тест-запись хранится в `frontmatter` поле `tested:` как multiline YAML scalar:
  ```yaml
  tested: |
    2026-05-03 on claude+gemini.
    Canonical prompt: "Review for SQL injection: ..."
    Expected: returns JSON with findings array, severity in {critical,high,medium,low,info}.
  ```
  Это поле **не используется парсером** (попадает в `meta` dict но игнорируется), и таким образом **не загрязняет `system_prompt`**. HTML-комментарии в body **запрещены** community pack policy.
- [ ] **Naming policy:** community persona names НЕ должны коллидировать с built-in (`default | architect | reviewer | researcher | researcher_current | coder | skeptic | planner`). Зафиксировать список reserved names в `Docs/persona-file-contract.md` и в schema validator (см. B-01)
- [ ] **Length policy:** hard limit `system_prompt` ≤ 800 chars (community), ≤ 500 chars предпочтительно (best practice). Validator (B-01) делает hard-fail на > 800
- [ ] **Update policy:** `version:` поле во frontmatter позволит будущему `persona doctor` тулу детектить устаревшие локальные копии. В IT-007 — только записываем; команда `doctor` — backlog
- [ ] `Docs/persona-file-contract.md` ссылается из `Docs/plans/iterations/it007-community-personas.md`

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | Docs/persona-file-contract.md |

## Проверка

1. `Docs/persona-file-contract.md` существует, содержит все 5 секций (required/optional/body/errors/override)
2. Поведение, описанное в "Поведение при ошибках", сверено с реальным кодом `personas/__init__.py:65-92` — ничего не выдумано
3. Reserved-names list совпадает с `consult_mcp/personas/*.md`
