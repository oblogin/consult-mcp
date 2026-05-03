---
title: "B-03: README + CHANGELOG"
task_id: "B-03"
block: "B — Tests & docs"
iteration: "IT-010"
status: done
priority: Must
assignee: "programmer"
depends_on: [B-01, B-02]
blocks: []
estimated_size: S
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it010
  - docs
---

# B-03: README + CHANGELOG

> Блок: [[it010-delegate-implementation#Блок B Tests docs|B — Tests & docs]]

## Описание

Документация для `delegate_implementation`:
- README раздел «Workflows → Plan→Implement→Review one-shot» с примером.
- Обновление таблицы «Tools» с новой записью.
- CHANGELOG entry для 0.5.0.
- Roadmap «What's next»: вычеркнуть IT-010, оставить IT-006/007/008/009.

## Acceptance Criteria

- [ ] README.md: раздел «Workflows» расширен подсекцией с примером:
  ```python
  result = await delegate_implementation(
      task="Add /healthz endpoint",
      base_path="/abs/repo",
      planner_agent="claude",
      implementer_agent="codex",
      reviewer_agents=["claude", "gemini"],
  )
  # result["plan"], result["implementation"], result["reviews"]
  ```
- [ ] README.md «Tools» таблица: новая строка `delegate_implementation` с описанием 1 строкой
- [ ] README.md упоминание `CONSULT_MCP_ALLOWED_BASE` (тот же контракт что у `implement`)
- [ ] README.md «What's next» — IT-010 вычеркнут
- [ ] CHANGELOG.md: entry `## [0.5.0] — 2026-XX-XX` с пунктами:
  - Added: `delegate_implementation` MCP tool — оркестрирует plan→implement→review одним вызовом
  - Refactored: `planner`, `implement`, `diff_review` тулы выделили `*_impl` функции для composability (no behavior change)
- [ ] `Docs/plans/iterations/it010-delegate-implementation.md` status=done, date_completed заполнен
- [ ] Все task'и IT-010 frontmatter status=done

## Файлы

| Действие | Путь |
|----------|------|
| Изменить | README.md |
| Изменить | CHANGELOG.md |
| Изменить | Docs/plans/iterations/it010-delegate-implementation.md (status, date_completed) |
| Изменить | Docs/plans/iterations/it010/A-01..B-02 (status=done) |

## Проверка

1. `grep -c delegate_implementation README.md` ≥ 3 (примеры + таблица + workflows)
2. `head -20 CHANGELOG.md` показывает 0.5.0 entry
3. `Docs/plans/iterations/it010-delegate-implementation.md` frontmatter `status: done`
