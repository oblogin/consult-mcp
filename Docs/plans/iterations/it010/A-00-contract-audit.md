---
title: "A-00: Contract audit & freeze для planner / implement / diff_review / codereview"
task_id: "A-00"
block: "A — Композитный тул"
iteration: "IT-010"
status: done
priority: Must
assignee: "programmer"
depends_on: []
blocks: [A-01, A-02]
estimated_size: XS
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it010
  - contracts
  - audit
---

# A-00: Contract audit & freeze

> Блок: [[it010-delegate-implementation#Блок A Композитный тул|A — Композитный тул]]

## Описание

**Зачем добавлено:** ревью совета (claude+codex, 2026-05-03) выделило это как HIGH/BLOCKER риск. Extract `_planner_impl / _implement_impl / _diff_review_impl / _codereview_impl` из тонких MCP-обёрток безопасен **только если** мы знаем точно, что в декораторе `@mcp.tool()` сейчас НЕТ скрытой логики (нормализация args, exception→envelope wrap, serialization). Без этого audit — A-02 разойдётся с прямым вызовом тех же тулов и тихо сломает v0.4.0.

Дополнительно — composite тул ветвит review по форме `impl_result` (`diff.text` / `partial_diff.diff_text` / `files_modified`). Эти поля сейчас нигде не зафиксированы как контракт. Закрепляем явно перед extraction.

## Acceptance Criteria

- [ ] Файл `Docs/internal_contracts.md` создан и содержит 4 секции:
  - `PlannerResult` — точные поля success/error/parse_error путей. Перечислить ключи, типы, обязательность. Source of truth — `tools/planner.py` v0.4.0
  - `ImplementResult` — поля success path (`response`, `mode`, `files_modified`, `files_created`, `files_deleted`, `diff` если git), error path (`error`, `partial_diff`, `metadata`). Гарантированное поле для review-fallback: `files_modified | files_created` всегда заполнены (даже в mtime-mode и при partial failure)
  - `DiffReviewResult` — поля success/error пути, structure responses
  - `CodeReviewResult` — то же
- [ ] Для каждого тула — секция «Что делает декоратор `@mcp.tool()` поверх `*_impl`»: список нормализаций / wraps / exception envelope, которые останутся в декораторе после extraction. Если декоратор сейчас pass-through — это явно зафиксировать (нечего извлекать кроме сигнатуры)
- [ ] Для каждого тула — параграф «Что extract в `*_impl`» — итоговая сигнатура внутренней функции после A-02 рефакторинга
- [ ] Регрессионная проверка плана: записать команду `pytest -q tests/test_tool_planner.py tests/test_tool_implement.py tests/test_tool_diff_review.py tests/test_tool_codereview.py` — она должна оставаться зелёной после A-02 без изменений в существующих тестах (т.е. публичный контракт декоратора не меняется)
- [ ] В `internal_contracts.md` зафиксирована **Status Taxonomy** для composite тула:
  - `success` — все три стадии ok
  - `partial_success` — implement ok, ≥1 reviewer fail (или review skipped)
  - `partial_error` — implement fail, plan ok, reviews по partial_diff/files (best-effort)
  - `error` — plan fail (stop)
- [ ] В `internal_contracts.md` зафиксирована форма `extract_review_payload(impl_result) -> {diff_text: str | None, modified_files: list[str] | None}` — единая точка нормализации для review ветвления

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | Docs/internal_contracts.md |

## Проверка

1. `internal_contracts.md` существует, содержит все 4 секции + status taxonomy + extract_review_payload spec
2. Перечитать 4 файла `tools/{planner,implement,diff_review,codereview}.py` — каждое поле, упомянутое в `internal_contracts.md`, действительно эмитится в реальной реализации (sanity check)
3. Если в audit обнаружено расхождение между фактическим поведением тула и предположениями A-02 pseudocode — **STOP**, обновить A-02 до старта A-01
