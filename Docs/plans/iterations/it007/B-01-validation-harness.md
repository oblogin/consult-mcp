---
title: "B-01: Persona validation harness (CI gate)"
task_id: "B-01"
block: "B — Validation & docs"
iteration: "IT-007"
status: done
priority: Must
assignee: "programmer"
depends_on: [A-00, A-01]
blocks: [B-02]
estimated_size: S
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it007
  - tests
  - ci
---

# B-01: Persona validation harness

> Блок: [[it007-community-personas#Блок B Validation docs|B — Validation & docs]]

## Описание

**Зачем добавлено:** ревью 2026-05-03 выделило HIGH issue — 12 manual runs без harness гниют, «Tested 2026-XX-XX» комментарии деградируют, нет CI gating. Решение: добавить lightweight harness который при каждом `pytest` валидирует ВСЕ community personas против контракта из A-00.

Harness НЕ запускает реальные CLI (manual quality testing остаётся на этапе PR), но проверяет:
- frontmatter schema (required fields, types)
- name НЕ в reserved built-in list
- `system_prompt` length ≤ 800 chars
- `system_prompt` не содержит HTML-комментарии (`<!--`)
- `tested:` поле присутствует и непустое (доказательство что автор хотя бы раз прогнал)
- file size < 1500 bytes total

## Acceptance Criteria

- [ ] Файл `scripts/validate_personas.py` создан с CLI: `python -m scripts.validate_personas <dir>` → exit 0/1
- [ ] Скрипт принимает 1+ путей к директориям с .md файлами
- [ ] Для каждого `.md`:
  - Парсит через `consult_mcp.personas._parse_persona_file`
  - Если parser вернул None → exit 1 с указанием файла и причины из лога
  - Проверяет `meta["name"]` НЕ в `RESERVED_BUILTIN_NAMES = {default, architect, reviewer, researcher, researcher_current, coder, skeptic, planner}`
  - Проверяет `len(persona.system_prompt) <= 800`
  - Проверяет `"<!--" not in body` (regex по сырому body, не по `.strip()`-нутому)
  - Проверяет `meta.get("tested")` truthy и `len(meta["tested"]) >= 20` (минимальная запись «когда + где + ожидание»)
  - Проверяет `file_size < 1500`
- [ ] Файл `tests/test_community_personas.py` создан с тестами:
  - `test_validation_harness_passes_on_examples_community()` — запускает validator на `examples/personas/community/` и проверяет exit 0 + ≥3 personas прошли
  - `test_reserved_names_rejected()` — pytest tmp_path с persona named `reviewer` → validator exits 1
  - `test_html_comment_rejected()` — tmp persona с `<!-- ... -->` в body → validator exits 1
  - `test_oversized_prompt_rejected()` — tmp persona с body > 800 chars → exits 1
  - `test_missing_tested_field_rejected()` — tmp persona без `tested:` → exits 1
- [ ] Тесты проходят с pytest по умолчанию (`pytest -m "not smoke" -q`)
- [ ] `pyproject.toml`: scripts/ директория включена в sdist (если ещё нет)

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | scripts/validate_personas.py |
| Создать  | tests/test_community_personas.py |
| Изменить | pyproject.toml (sdist include) |

## Проверка

1. `python -m scripts.validate_personas examples/personas/community` → exit 0
2. `python -m scripts.validate_personas examples/personas/community --fail-on-warning` → consistent exit
3. `pytest tests/test_community_personas.py -v` — все passed
4. Простая регрессия: добавить плохую persona вручную → validator exits 1 с понятным сообщением
