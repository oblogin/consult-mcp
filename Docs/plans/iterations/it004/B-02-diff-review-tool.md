---
title: "B-02: diff_review tool"
task_id: "B-02"
block: "B — diff_review"
iteration: "IT-004"
status: done
priority: Must
assignee: "programmer"
depends_on: [B-01]
blocks: [D-01]
estimated_size: M
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it004
  - review
---

# B-02: diff_review tool

> Блок: [[it004-niche-tools#Блок B diff_review|B — diff_review]]

## Описание

Variant of `codereview` (IT-002) специально для git diff. Отличается focus'ом prompt'а — не general findings, а risks/regressions/breaking changes.

Подпись:
```python
@mcp.tool()
async def diff_review(
    agents: list[str],
    diff_text: str | None = None,
    git_ref: str | None = None,
    cwd: str | None = None,
    focus: str = "",
    timeout_seconds: float | None = None,
) -> dict:
    """Review a git diff for regressions, risks, breaking changes."""
```

Workflow:
1. Валидация: agents непустой; ровно один из {diff_text, git_ref} задан (mutually exclusive)
2. Если git_ref — требуем cwd; load через `load_diff_from_git(git_ref, cwd)`
3. Если diff_text напрямую — используем как есть
4. Empty diff → return success с `summary="No changes"`, без вызовов агентов
5. Prompt: `f"# Git diff review\n\nFocus: {focus or 'risks, regressions, breaking changes'}\n\n## Diff\n```diff\n{diff_text}\n```\n\n## Task\nIdentify risks, regressions, breaking changes. Severity-tag findings (CRITICAL/HIGH/MEDIUM/LOW)."`
6. `run_parallel(agents, prompt, persona="reviewer")` — N агентов параллельно
7. Top-level result: same shape как codereview (reviews list + summary)

## Acceptance Criteria

- [x] Файл `src/consult_mcp/tools/diff_review.py` содержит `@mcp.tool()` функцию `diff_review`
- [x] Сигнатура соответствует описанию
- [x] Ни diff_text ни git_ref не заданы → error type=missing_input
- [x] Оба заданы → error type=mutually_exclusive
- [x] git_ref без cwd → error type=missing_cwd
- [x] git_ref + invalid cwd → propagated RuntimeError → error type=git_error
- [x] Empty diff → return success без CLI invokes
- [x] persona всегда "reviewer" (хардкод как в codereview)
- [x] Используются `_common.run_parallel` и `parse_findings` из IT-002
- [x] Логирование: `"diff_review: agents=[X] source=<diff_text|git_ref> diff_size=N → succeeded=K"`

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/tools/diff_review.py |
| Изменить | src/consult_mcp/tools/__init__.py |

## Проверка

1. `tools/list` → запись diff_review
2. Real test с raw diff_text: `diff_review(agents=["gemini"], diff_text="diff --git a/x.py b/x.py\n...")` → success с findings
3. Real test с git_ref: `diff_review(agents=["claude"], git_ref="HEAD~1..HEAD", cwd="/test/repo")` — работает
4. Empty diff → status=success, summary="No changes", agents не вызываются
5. Both diff_text и git_ref → error mutually_exclusive
