---
title: "B-01: git diff loader helper"
task_id: "B-01"
block: "B — diff_review"
iteration: "IT-004"
status: done
priority: Must
assignee: "programmer"
depends_on: []
blocks: [B-02]
estimated_size: S
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it004
  - git
---

# B-01: git diff loader helper

> Блок: [[it004-niche-tools#Блок B diff_review|B — diff_review]]

## Описание

Хелпер для извлечения diff text по `git_ref` (например "HEAD~3..HEAD"). Используется в `diff_review` (B-02) когда пользователь даёт ref вместо raw text.

API:
```python
async def load_diff_from_git(ref: str, cwd: str, max_size: int = 200_000) -> str:
    """Run `git diff <ref>` in cwd, return diff text. Raises RuntimeError on failure."""
```

Реализация — `asyncio.create_subprocess_exec("git", "diff", ref, cwd=cwd, ...)`. Парсим stdout, проверяем lim. Если git not in PATH — RuntimeError с понятным message.

Поддерживаем разные форматы ref:
- `HEAD~3..HEAD` — range
- `<commit_sha>` — diff с parent
- `<branch_a>..<branch_b>` — diff между branches
- `--cached` или `--staged` — staged changes
- `<file_path>` (не ref) — git diff на файл (текущие unstaged)

Простая heuristic: если ref содержит `..` — range; если starts с `--` — флаг; если файл существует в cwd — diff на файл; иначе — diff с parent (`git diff <ref>~1 <ref>`).

## Acceptance Criteria

- [x] Файл `src/consult_mcp/utils/git_loader.py` содержит async function `load_diff_from_git`
- [x] Использует `asyncio.create_subprocess_exec("git", ...)` в `cwd`
- [x] git not in PATH → `RuntimeError("git not found in PATH")`
- [x] cwd не существует → `RuntimeError("cwd does not exist: ...")`
- [x] cwd не git repo → `RuntimeError("not a git repository: ...")`
- [x] git command failed (e.g. unknown ref) → `RuntimeError("git diff failed: ...")` с stderr excerpt
- [x] Diff text > max_size → clamp + add suffix `\n[... truncated, full diff was X bytes ...]`
- [x] Empty diff (no changes) → возвращаем пустую строку без error
- [x] Unit test: mock subprocess для разных сценариев (success, git not found, ref not found)

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/utils/git_loader.py |

## Проверка

1. Real test: создать git repo с коммитом → `load_diff_from_git("HEAD~1..HEAD", cwd=repo)` возвращает diff
2. cwd не git repo → RuntimeError
3. Unknown ref → RuntimeError с git stderr
4. Большой diff (>200KB) → clamped с suffix
