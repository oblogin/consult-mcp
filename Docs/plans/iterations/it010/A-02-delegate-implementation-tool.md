---
title: "A-02: delegate_implementation tool"
task_id: "A-02"
block: "A — Композитный тул"
iteration: "IT-010"
status: done
priority: Must
assignee: "programmer"
depends_on: [A-00, A-01]
blocks: [B-01]
estimated_size: M
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it010
  - delegate_implementation
---

# A-02: delegate_implementation tool

> Блок: [[it010-delegate-implementation#Блок A Композитный тул|A — Композитный тул]]

> **Версия 1.1 (2026-05-03):** добавлены codereview fallback, parse_error guard, status taxonomy, fix mutable default, extract_review_payload helper после ревью совета (claude+codex+gemini). Зависимость от A-00 (contract audit) — все contracts берутся из `Docs/internal_contracts.md`.

## Описание

MCP-тул, который оркестрирует три стадии:

1. **Plan** — внутренний вызов `planner` тула (через `_planner_impl` хелпер из A-00 audit)
2. **Implement** — рендер плана в markdown через `render_plan_to_markdown`, передача в `implement` тул (mutation rights, использует все его guard'ы CONSULT_MCP_ALLOWED_BASE)
3. **Review** — параллельный fan-out reviewers через `diff_review` (если diff text доступен) или **`codereview` (fallback по списку modified files)**

Подпись:
```python
@mcp.tool()
async def delegate_implementation(
    task: str,
    base_path: str,
    planner_agent: str = "claude",
    implementer_agent: str = "codex",
    reviewer_agents: list[str] | None = None,   # see default-resolver below
    plan_depth: str = "tree",
    plan_timeout: float = 120.0,
    implement_timeout: float = 1800.0,
    review_timeout: float = 120.0,
    constraints: str = "",
) -> dict:
    """Plan→Implement→Review in one MCP call."""
```

**Default reviewer_agents resolution** (фикс mutable default + правило «exclude implementer»):
```python
if reviewer_agents is None:
    pool = ["claude", "gemini", "codex"]
    reviewer_agents = [a for a in pool if a != implementer_agent][:2]
elif reviewer_agents == []:
    # explicit empty = skip review entirely
    pass
```

Workflow псевдокод:
```python
# Stage 1: plan
plan_result = await _planner_impl(planner_agent, task, depth=plan_depth, timeout=plan_timeout)
if plan_result["status"] != "success":
    return error_shape(stage_failed="plan", plan=plan_result)

# parse_error guard (HIGH issue from review)
if plan_result.get("parse_error"):
    raw = plan_result.get("raw_response", "").strip()
    if not raw:
        return error_shape(stage_failed="plan", reason="parser_failed_no_raw_output")
    plan_text = raw
else:
    plan_text = render_plan_to_markdown(plan_result["plan"])

# Stage 2: implement (через _implement_impl с CONSULT_MCP_ALLOWED_BASE гардом)
impl_result = await _implement_impl(
    agent=implementer_agent, plan=plan_text, base_path=base_path,
    constraints=constraints, timeout=implement_timeout,
)

# Stage 3: review — единая нормализация payload (claude #4 from review)
payload = extract_review_payload(impl_result)
if reviewer_agents == []:
    review_results = {"status": "skipped", "reason": "explicit_empty_reviewers"}
elif payload.diff_text:
    review_results = await _diff_review_impl(
        agents=reviewer_agents, diff_text=payload.diff_text, timeout=review_timeout,
    )
elif payload.modified_files:
    # codereview fallback (BLOCKER fix from codex review)
    review_results = await _codereview_impl(
        agents=reviewer_agents, files=payload.modified_files, base_path=base_path,
        timeout=review_timeout,
    )
else:
    review_results = {"status": "skipped", "reason": "no_changes_detected"}

# Status taxonomy (HIGH issue from review)
overall_status = compute_status(plan_result, impl_result, review_results)

return {
    "status": overall_status,
    "stage_failed": stage_failed_marker(impl_result, review_results),
    "plan": plan_result,
    "implementation": impl_result,
    "reviews": review_results,
    "metadata": {
        "duration_seconds_per_stage": {...},
        "implementer": implementer_agent,
        "reviewers": reviewer_agents,
    },
}
```

## Acceptance Criteria

### Контракты + extraction

- [ ] Файл `src/consult_mcp/tools/delegate_implementation.py` содержит `@mcp.tool()` функцию `delegate_implementation`
- [ ] **Все 4** внутренних тула (`planner`, `implement`, `diff_review`, `codereview`) вызываются через выделенные `*_impl` функции — НЕ через MCP RPC
- [ ] `*_impl` extraction соответствует contract из `Docs/internal_contracts.md` (создан в A-00)
- [ ] Существующие тесты `test_tool_planner.py`, `test_tool_implement.py`, `test_tool_diff_review.py`, `test_tool_codereview.py` всё ещё passing после extraction (regression test)

### Default resolution + validation

- [ ] `reviewer_agents: list[str] | None = None` — НЕ mutable default
- [ ] Default-resolver: pool excluding implementer, take first 2
- [ ] `reviewer_agents == []` (explicit) → skip review с reason="explicit_empty_reviewers"
- [ ] Валидация: `task` непустой; `base_path` абсолютный; `planner_agent`/`implementer_agent` в registry; все `reviewer_agents` в registry
- [ ] `plan_depth` validation как в `planner` (`flat`/`tree`)

### parse_error guard

- [ ] Если `plan_result.get("parse_error") == True` И `raw_response.strip() == ""` → return error_shape, stage_failed="plan", reason="parser_failed_no_raw_output". **Implementer НЕ запускается** (защита от 1800s холостого implement_timeout)
- [ ] Если parse_error И raw_response непустой → используется как plan_text напрямую

### Codereview fallback

- [ ] `extract_review_payload(impl_result) -> {diff_text: str | None, modified_files: list[str] | None, base_path: str}` — единая нормализация, изолирует ветвление review от схемы impl_result
- [ ] Workflow: `if diff_text → _diff_review_impl; elif modified_files → _codereview_impl; else → skipped`
- [ ] Это **обязательно** — закрывает противоречие между Decision #4 и pseudocode (issue из ревью)

### Status taxonomy

- [ ] Возвращаемый `status` ∈ `{success, partial_success, partial_error, error}`:
  - `success` — все три стадии ok (`stage_failed: None`)
  - `partial_success` — implement ok, ≥1 reviewer fail или review skipped (`stage_failed: None`)
  - `partial_error` — implement fail, plan ok, reviews по partial_diff/files best-effort (`stage_failed: "implement"`)
  - `error` — plan fail, stop (`stage_failed: "plan"`)
- [ ] Helper `compute_status(plan, impl, reviews) -> str` — pure function, тестируется отдельно

### Per-stage durations + logging

- [ ] Per-stage durations в `metadata.duration_seconds_per_stage = {plan: X, implement: Y, review: Z}`
- [ ] Логирование: `"delegate_implementation: stage=<stage> agent=<X> done dur=<Y>s status=<...>"` для каждой стадии

### Versioning

- [ ] `pyproject.toml`: `version="0.5.0"`
- [ ] `src/consult_mcp/__init__.py`: `__version__ = "0.5.0"`

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/tools/delegate_implementation.py |
| Создать  | src/consult_mcp/tools/_review_payload.py (extract_review_payload) |
| Изменить | src/consult_mcp/tools/__init__.py (re-export) |
| Изменить | src/consult_mcp/tools/planner.py (extract `_planner_impl`) |
| Изменить | src/consult_mcp/tools/implement.py (extract `_implement_impl`) |
| Изменить | src/consult_mcp/tools/diff_review.py (extract `_diff_review_impl`) |
| Изменить | src/consult_mcp/tools/codereview.py (extract `_codereview_impl`) |
| Изменить | pyproject.toml |
| Изменить | src/consult_mcp/__init__.py |

## Проверка

1. `tools/list` → запись `delegate_implementation`
2. Real run: `delegate_implementation(task="Add a /healthz endpoint to existing FastAPI app at <path>", base_path=<test repo>)` → возврат `{status: success, plan, implementation, reviews}`
3. Sabotage planner (передать невалидный agent name) → `{status: error, stage_failed: plan}`
4. Sabotage implement (base_path вне `CONSULT_MCP_ALLOWED_BASE`) → `{status: partial_error, stage_failed: implement, plan: ok}`
5. parse_error + empty raw → stop с reason="parser_failed_no_raw_output"
6. Implementer=claude → reviewer_agents auto = ["gemini", "codex"] (исключая claude)
7. `reviewer_agents=[]` → `reviews.status="skipped", reason="explicit_empty_reviewers"`
8. mtime mode (non-git base_path) → review fallback на codereview сработал
9. Existing tests `test_tool_*.py` всё ещё passing после extraction
