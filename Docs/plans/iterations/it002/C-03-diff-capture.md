---
title: "C-03: Git diff capture"
task_id: "C-03"
block: "C — implement tool"
iteration: "IT-002"
status: done
priority: Must
assignee: "programmer"
depends_on: [C-02]
blocks: [D-01]
estimated_size: S
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it002
  - git
---

# C-03: Git diff capture

> Блок: [[it002-specialized-tools#Блок C implement tool|C — implement tool]]

## Описание

Утилита для capture'а изменений сделанных агентом в `base_path`. Два режима: `git` (полный unified diff) и `mtime` (file-mtime tracking когда git недоступен). Используется в `implement` (C-02).

API:
```python
class DiffCapture:
    def __init__(self, base_path: str): ...
    @property
    def mode(self) -> str: ...   # "git" или "mtime", auto-detected в __init__
    async def baseline(self) -> object: ...   # opaque baseline (str для git, dict для mtime)
    async def diff(self, baseline: object) -> dict: ...
       # git mode returns: {mode:"git", files_modified, files_created, files_deleted,
       #                    diff_text, diff_stat, diff_text_truncated}
       # mtime mode returns: {mode:"mtime", files_modified, files_created, files_deleted}
```

**Git mode**:
- `baseline()` — `git stash create -u` (создаёт stash sha без изменения worktree) или fallback к `git rev-parse HEAD` если worktree clean. Возвращает sha-string.
- `diff(baseline)` — `git diff --name-status <baseline> HEAD -- <base_path>` для files list, плюс `git diff <baseline> HEAD` для full diff text, `git diff --stat <baseline> HEAD` для stat summary
- Untracked files: `git diff` их не видит. Используем `git ls-files --others --exclude-standard` до и после.
- Big diffs: clamp diff_text к 50 KB; > → `diff_text_truncated: true` + первые 50 KB. Полный diff в отдельный файл `~/.consult-mcp/diffs/<timestamp>.patch`.
- Cleanup: stash sha остаётся в reflog (не критично, отрабатывается gc).

**Mtime mode** (без git):
- `baseline()` рекурсивно идёт по `base_path`, собирает `dict[relative_path, (mtime_ns, size)]`. Исключает: `.git/`, `__pycache__/`, `.venv/`, `node_modules/`, `dist/`, `*.pyc`, `.DS_Store`. Возвращает dict.
- `diff(baseline)` снова сканирует, сравнивает:
  - В новом snapshot но нет в baseline → `files_created`
  - В baseline но нет в новом → `files_deleted`
  - В обоих, но `mtime_ns` или `size` отличается → `files_modified`
- Без unified diff text — у нас просто нет старой версии для сравнения. `diff_text` отсутствует в response.

## Acceptance Criteria

- [x] Файл `src/consult_mcp/utils/diff_capture.py` содержит класс `DiffCapture`
- [x] `__init__` auto-detects mode: `.git/` exists → `mode="git"`, иначе → `mode="mtime"`
- [x] **Git mode**: `baseline()` возвращает sha-string; `diff()` возвращает dict с `mode:"git"`, `files_modified`, `files_created`, `files_deleted`, `diff_text`, `diff_stat`, `diff_text_truncated`
- [x] Git mode: untracked files обрабатываются — попадают в `files_created` (не теряются)
- [x] Git mode: diff text > 50 KB clamped, флаг `diff_text_truncated=true`, full версия сохраняется в `~/.consult-mcp/diffs/<timestamp>.patch`
- [x] **Mtime mode**: `baseline()` возвращает dict[relpath → (mtime_ns, size)]; `diff()` возвращает dict с `mode:"mtime"`, `files_modified`, `files_created`, `files_deleted` (без `diff_text`)
- [x] Mtime mode исключает каталоги: `.git/`, `__pycache__/`, `.venv/`, `node_modules/`, `dist/`, и файлы `*.pyc`, `.DS_Store`
- [x] Все git вызовы — async через `asyncio.create_subprocess_exec`
- [x] Mtime сканирование — sync (быстро для типичных репо), но обёрнуто в `asyncio.to_thread` для consistency с async API
- [x] Если git mode но git command fails (например, base_path стал не-git между init и diff) — fallback на mtime mode + warning log
- [x] `implement.py` (C-02) интегрирует `DiffCapture` корректно (вызов до и после CLI)
- [x] Unit tests: 6 кейсов — git mode happy path, git mode untracked detection, git mode large diff truncation, mtime mode happy path, mtime mode excludes irrelevant paths, fallback git→mtime при git command failure

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/utils/__init__.py |
| Создать  | src/consult_mcp/utils/diff_capture.py |
| Изменить | src/consult_mcp/tools/implement.py (интеграция) |

## Проверка

1. Git mode: создать тестовый git репо, изменить файл вручную → `DiffCapture(repo).baseline()` + edit + `diff(baseline)` → mode="git", files_modified содержит изменённый файл
2. Git mode: создать untracked файл → diff содержит его в `files_created`
3. Git mode: удалить файл → `files_deleted`
4. Git mode: изменить файл на 100 KB → `diff_text_truncated=true`, файл в `~/.consult-mcp/diffs/`
5. Mtime mode: создать обычную папку (без .git), изменить файлы → mode="mtime", files_modified правильно определяется через mtime+size
6. Mtime mode: создать `.venv/file.txt` → НЕ попадает в diff (excluded path)
7. Fallback: git repo с corrupted refs → mode auto-fallback на mtime, warning log
