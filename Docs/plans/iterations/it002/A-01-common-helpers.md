---
title: "A-01: Common helpers (_common.py)"
task_id: "A-01"
block: "A — codereview tool"
iteration: "IT-002"
status: done
priority: Must
assignee: "programmer"
depends_on: []
blocks: [A-02, A-03, B-01, B-02, C-02]
estimated_size: S
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it002
  - helpers
---

# A-01: Common helpers (_common.py)

> Блок: [[it002-specialized-tools#Блок A codereview tool|A — codereview tool]]

## Описание

Общий модуль `tools/_common.py` с тремя хелперами которыми пользуются все 4 новых тулзов. Цель — DRY и единообразное обращение с агентами/персонами.

`load_files_into_prompt(files: list[str], max_per_file: int = 100_000, max_total: int = 500_000) -> str` — читает указанные файлы, конкатенирует с разделителями `=== <path> ===`, проверяет лимиты, raise `ValueError` если превышены.

`run_with_persona(agent_name: str, prompt: str, persona_name: str = "default", timeout: float | None = None) -> dict` — общий wrapper над `_AGENTS.get().run()` с обработкой `CLIAgentError` и формированием единого error/success dict (как в `consult` D-02). Используется внутри тулзов чтобы не дублировать try/except.

`run_parallel(agents: list[str], prompt: str, persona_name: str = "default", timeout: float | None = None) -> list[dict]` — параллельный запуск через `asyncio.gather`. Возвращает список per-agent dict'ов в исходном порядке. Используется в codereview, consensus, challenge.

Также bump `pyproject.toml` версии до `0.2.0`.

## Acceptance Criteria

- [x] Файл `src/consult_mcp/tools/_common.py` содержит три функции: `load_files_into_prompt`, `run_with_persona`, `run_parallel`
- [x] `load_files_into_prompt` raise `ValueError("file_too_large")` если single file > max_per_file байт
- [x] `load_files_into_prompt` raise `ValueError("total_too_large")` если суммарно > max_total
- [x] `load_files_into_prompt` raise `FileNotFoundError` если хоть один файл не существует
- [x] Вывод `load_files_into_prompt`: формат `=== {path} ===\n{content}\n\n` для каждого файла
- [x] `run_with_persona` возвращает dict в том же формате что `consult` D-02 (status/agent/persona/response/metadata|error)
- [x] `run_parallel` принимает list агентов, возвращает list dict'ов в исходном порядке (asyncio.gather + return_exceptions=False)
- [x] `pyproject.toml`: `version = "0.2.0"`
- [x] **Refactor IT-001/D-02**: `consult` tool переписан использовать `run_with_persona` вместо inline дублирования (DRY — консистентный error format между `consult` и новыми тулами)
- [x] **Refactor verification**: после рефакторинга все IT-001 smoke tests (`test_smoke.py`) проходят без изменений в самих тестах — внешний контракт `consult` идентичен
- [x] Unit tests: `test__common.py` с 5 тестами на хелперы (file too large, total too large, file not found, run_with_persona success/error)

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/tools/_common.py |
| Создать  | tests/test__common.py |
| Изменить | pyproject.toml |

## Проверка

1. `python -c "from consult_mcp.tools._common import load_files_into_prompt; print(load_files_into_prompt(['README.md']))"` — выводит контент с разделителем
2. `pytest tests/test__common.py -v` — 5 тестов passed
3. Создать файл 200 KB → `load_files_into_prompt([big_file], max_per_file=100_000)` raise `ValueError("file_too_large")`
4. `pip install -e .` → `python -c "import consult_mcp; print(consult_mcp.__version__)"` выводит `0.2.0`
