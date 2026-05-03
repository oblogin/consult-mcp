---
title: "B-01: Unit tests с mocked sub-tools"
task_id: "B-01"
block: "B — Tests & docs"
iteration: "IT-010"
status: done
priority: Must
assignee: "programmer"
depends_on: [A-02]
blocks: [B-03]
estimated_size: S
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it010
  - tests
---

# B-01: Unit tests с mocked sub-tools

> Блок: [[it010-delegate-implementation#Блок B Tests docs|B — Tests & docs]]

> **Версия 1.1 (2026-05-03):** минимум поднят с 8 до 10 тестов после ревью совета (claude #7). Покрыта матрица `stage × outcome` + edge cases для status taxonomy и codereview fallback.

## Описание

Юнит-тесты для `delegate_implementation`, мокирующие 4 внутренних `_impl` функции (`_planner_impl`, `_implement_impl`, `_diff_review_impl`, `_codereview_impl`). Цель — покрыть оркестрационную логику и пути обработки ошибок без обращения к реальным CLI.

Также юнит-тесты для:
- `_plan_renderer.render_plan_to_markdown` (см. A-01 проверки)
- `_review_payload.extract_review_payload` — нормализация impl_result для review ветвления
- `compute_status(plan, impl, reviews) -> str` — pure helper для status taxonomy

## Acceptance Criteria

- [ ] `tests/test_tool_delegate_implementation.py` создан и содержит **≥ 10 тестов** (матрица stage × outcome):
  1. **Happy path:** plan ok → implement ok → reviews ok → `status=success`, все артефакты заполнены
  2. **Plan error:** → `status=error, stage_failed=plan`, implement и reviews не вызывались (assert mock call_count == 0)
  3. **Parse_error + raw_response непустой:** → используется raw_response как plan_text (assert implement получил raw text)
  4. **Parse_error + empty raw:** → stop с `reason=parser_failed_no_raw_output`, implement НЕ вызван
  5. **Implement error с partial_diff:** → `status=partial_error, stage_failed=implement`, reviews вызвались по partial_diff
  6. **Implement error без diff но с modified_files:** → `status=partial_error`, **codereview fallback** вызвался
  7. **Implement error без diff и без modified_files:** → `status=partial_error, reviews.status=skipped`
  8. **Review per-reviewer error (1 из 2 fail):** → overall `status=partial_success`, error в reviews\[failed_name\]
  9. **All reviewers fail:** → `status=partial_success`, все errors в reviews
  10. **Validation: невалидный `planner_agent`:** → error type=unknown_agent ДО вызова planner
  11. **Validation: невалидный `reviewer_agents` (один из списка):** → error type=unknown_agent
  12. **`reviewer_agents` default resolution:** implementer=claude → auto-pool = [gemini, codex]; implementer=codex → [claude, gemini]
  13. **`reviewer_agents=[]`:** → `reviews.status=skipped, reason=explicit_empty_reviewers`
  14. **Per-stage durations:** все три ключа `plan, implement, review` присутствуют в metadata.duration_seconds_per_stage
- [ ] `tests/test_plan_renderer.py` создан, тесты как описано в A-01 «Проверка»
- [ ] `tests/test_review_payload.py` создан:
  - `extract_review_payload` для git-mode impl_result → diff_text заполнен
  - mtime-mode → modified_files заполнено, diff_text=None
  - error path с partial_diff (git) → diff_text из partial_diff
  - error path без partial_diff но с files_modified → modified_files
  - empty impl_result → both None
- [ ] `tests/test_compute_status.py` создан — pure function tests для status taxonomy (≥4 cases)
- [ ] Все тесты используют `pytest-asyncio` и mockируют через `monkeypatch.setattr`/`AsyncMock` — не зависят от реальных CLI
- [ ] Тесты проходят без `[tui]`/`[web]` deps
- [ ] `pytest -m "not smoke" -q` — все тесты passed (включая существующие 396 + новые ≥ 18)

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | tests/test_tool_delegate_implementation.py |
| Создать  | tests/test_plan_renderer.py |
| Создать  | tests/test_review_payload.py |
| Создать  | tests/test_compute_status.py |

## Проверка

1. `pytest tests/test_tool_delegate_implementation.py -v` — ≥ 10 passed
2. `pytest tests/test_plan_renderer.py tests/test_review_payload.py tests/test_compute_status.py -v` — все passed
3. `pytest -m "not smoke" -q` — общее число passed увеличилось на ≥ 18 (10 + 4 renderer + 5 payload + 4 status)
