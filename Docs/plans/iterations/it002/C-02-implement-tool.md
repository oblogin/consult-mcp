---
title: "C-02: implement tool"
task_id: "C-02"
block: "C — implement tool"
iteration: "IT-002"
status: done
priority: Must
assignee: "programmer"
depends_on: [C-01]
blocks: [C-03, D-01]
estimated_size: M
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it002
  - implement
---

# C-02: implement tool

> Блок: [[it002-specialized-tools#Блок C implement tool|C — implement tool]]

## Описание

MCP-tool `implement` — мутирующая делегация. Главный use case: "Claude план → Codex реализует → Claude+Gemini ревьюят". Запускает CLI с правом на запись в `base_path`, агент модифицирует/создаёт файлы, тул возвращает diff и список mod files.

Подпись:
```python
@mcp.tool()
async def implement(
    agent: str,
    plan: str,
    base_path: str,
    constraints: str = "",
    timeout_seconds: float = 600.0,  # дефолт 10 мин — implement обычно медленнее
) -> dict:
    """Delegate implementation to a CLI agent that can edit files in base_path."""
```

Workflow:
1. Валидация: `agent` есть в registry; `base_path` существует и это директория
2. Detect mode: если в `base_path` есть `.git/` → `mode="git"`, иначе → `mode="mtime"` (file-mtime fallback)
3. Snapshot baseline: `capture.baseline()` — git mode сохраняет git-state; mtime mode рекурсивно снимает `(path, mtime, size)` для каждого файла под `base_path` (исключая `.git/`, `__pycache__/`, `.venv/`)
4. Строим prompt: `f"## Plan\n{plan}\n\n{constraints_section}\n\n## Task\nImplement the plan in the current working directory. Modify or create files as needed. When done, provide a brief summary of what you changed."`
5. Вызываем `agent.run(prompt, cwd=base_path, allow_mutations=True, timeout=timeout_seconds)`
6. После завершения — `capture.diff(baseline)` → возвращает `{mode, files_modified, files_created, files_deleted, diff_text?, diff_text_truncated?}`. В git mode есть `diff_text`; в mtime mode — только список файлов без unified diff
7. Top-level result: `{status, agent, response, mode, files_modified, files_created, files_deleted, diff?, metadata}`

Если агент упал/timeout — возвращаем error, но всё равно пробуем capture diff (агент мог изменить часть файлов до падения).

## Acceptance Criteria

- [x] Файл `src/consult_mcp/tools/implement.py` содержит `@mcp.tool()` функцию `implement`
- [x] Сигнатура соответствует описанию (timeout default 600.0 — больше чем у consult)
- [x] Невалидный agent → error type=unknown_agent
- [x] `base_path` не существует → error type=base_path_not_found
- [x] `base_path` не директория → error type=base_path_not_dir
- [x] Mode auto-detected: `.git/` существует → `mode="git"`, иначе → `mode="mtime"` (НЕ error)
- [x] Используется `agent.run(cwd=base_path, allow_mutations=True)`
- [x] При successful run — diff capture через C-03 helper (после)
- [x] При CLI error — попытка capture diff всё равно делается (best effort), результат в `partial_diff` поле
- [x] Top-level response в git mode: `{status, agent, response, mode:"git", files_modified, files_created, files_deleted, diff, metadata}`
- [x] Top-level response в mtime mode: `{status, agent, response, mode:"mtime", files_modified, files_created, files_deleted, metadata}` (без `diff` — только список)
- [x] Логирование: `"implement: agent=X base_path=Y mode=Z plan_len=N → files_modified=K duration=Ts"`
- [x] Default timeout 600s (configurable)

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/tools/implement.py |
| Изменить | src/consult_mcp/tools/__init__.py |

## Проверка

1. `tools/list` → запись implement
2. Создать тестовый git репо в `/tmp/test-repo` с одним файлом → `implement(agent="codex", plan="Add a function `add` to test.py", base_path="/tmp/test-repo")` → файл изменён, response.files_modified содержит `test.py`, diff не пустой
3. `implement(agent="claude", plan="x", base_path="/nonexistent")` → error type=base_path_not_found
4. `implement(agent="claude", plan="x", base_path="/tmp")` (без `.git/`) → error type=base_path_not_git_repo
