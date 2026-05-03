---
title: "A-02: examples/personas/community/README.md"
task_id: "A-02"
block: "A — Personas + README"
iteration: "IT-007"
status: done
priority: Must
assignee: "programmer"
depends_on: [A-01]
blocks: [B-01]
estimated_size: S
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it007
  - personas
  - docs
---

# A-02: examples/personas/community/README.md

> Блок: [[it007-community-personas#Блок A Personas + README|A — Personas + README]]

## Описание

README в `examples/personas/community/` объясняет: что это коллекция, как install, namespace policy (имена не коллидируют с built-in), update policy (локальная копия — снапшот), для каждой persona — name + 1-line description + use case + рекомендуемый агент + canonical prompt пример.

## Acceptance Criteria

- [ ] Файл `examples/personas/community/README.md` создан
- [ ] Intro секция: "Curated community personas. Copy any to `~/.consult-mcp/personas/` to use. These are snapshots — re-copy after upgrade for latest version."
- [ ] Install snippet: `cp examples/personas/community/<name>.md ~/.consult-mcp/personas/`
- [ ] **Namespace policy секция:** «Community persona names are guaranteed not to collide with built-in personas (`default | architect | reviewer | researcher | researcher_current | coder | skeptic | planner`). User-dir copies override anything else on name match.»
- [ ] **Update policy секция:** «Each persona file has `version:` in frontmatter. After upgrading consult-mcp, compare with current `examples/personas/community/<name>.md` to see if your local copy is stale. A `consult-mcp persona doctor` helper is planned (see backlog).»
- [ ] Таблица всех **3** personas: name | description | best agent | canonical prompt example | tested on
- [ ] Раздел "Contributing": ссылка на `Docs/persona-file-contract.md` + правила (validate via `scripts/validate_personas.py`, no HTML comments in body, ≤ 800 chars)
- [ ] Длина файла: 50-150 строк

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | examples/personas/community/README.md |

## Проверка

1. README рендерится на github.com без broken links
2. Persona table содержит все 3 entries из A-01 (security_reviewer, perf_reviewer, regex_explainer)
3. Ссылка на `Docs/persona-file-contract.md` работает
4. Namespace policy секция явно перечисляет reserved built-in names
