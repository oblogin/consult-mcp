---
title: "B-02: Main README + CHANGELOG update"
task_id: "B-02"
block: "B — Validation & docs"
iteration: "IT-007"
status: done
priority: Should
assignee: "programmer"
depends_on: [B-01]
blocks: []
estimated_size: XS
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it007
  - docs
---

# B-02: Main README + CHANGELOG update

> Блок: [[it007-community-personas#Блок B Validation docs|B — Validation & docs]]

## Описание

В main README раздел "Personas → Adding your own" дополнить ссылкой на community pack + namespace policy. CHANGELOG entry для 0.7.0 с тремя personas + validation harness.

## Acceptance Criteria

- [ ] README раздел Personas содержит подсекцию "Community pack" с ссылкой на `examples/personas/community/README.md`
- [ ] README явно фиксирует namespace policy: «User personas in `~/.consult-mcp/personas/` override built-ins on name collision. Community personas use distinct names from built-ins (validated via `scripts/validate_personas.py`).»
- [ ] README ссылается на `Docs/persona-file-contract.md` (созданный в A-00) как single source of truth для формата
- [ ] CHANGELOG entry `## [0.7.0]` перечисляет:
  - Added: 3 community personas (`security_reviewer`, `perf_reviewer`, `regex_explainer`) в `examples/personas/community/`
  - Added: persona validation harness `scripts/validate_personas.py` + CI tests
  - Added: documented persona-file contract в `Docs/persona-file-contract.md`
- [ ] `pyproject.toml`: version = "0.7.0"
- [ ] `src/consult_mcp/__init__.py`: `__version__ = "0.7.0"`

## Файлы

| Действие | Путь |
|----------|------|
| Изменить | README.md |
| Изменить | CHANGELOG.md |
| Изменить | pyproject.toml |
| Изменить | src/consult_mcp/__init__.py |

## Проверка

1. `python -c "import consult_mcp; print(consult_mcp.__version__)"` → 0.7.0
2. README ссылка на community/README.md работает на github.com
3. README ссылка на persona-file-contract.md работает
