---
title: "A-01: Project scaffolding"
task_id: "A-01"
block: "A — Bootstrap & scaffolding"
iteration: "IT-001"
status: done
priority: Must
assignee: "programmer"
depends_on: []
blocks: [A-02, B-01, B-03, C-01, D-01]
estimated_size: S
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it001
  - bootstrap
---

# A-01: Project scaffolding

> Блок: [[it001-mvp-consult#Блок A Bootstrap & scaffolding|A — Bootstrap & scaffolding]]

## Описание

Создаём фундамент Python-пакета `consult_mcp`: дерево исходников `src/consult_mcp/`, `pyproject.toml` с зависимостью на `mcp>=1.0.0`, `LICENSE` (MIT), `.gitignore` для Python, минимальный `README.md` (полный — в E-02), `CLAUDE.md` с конвенциями для будущих сессий.

`pyproject.toml` определяет entry-point `consult-mcp = "consult_mcp.server:main"` чтобы `uvx` мог запустить сервер. Зависимости минимальны на этапе MVP — только `mcp>=1.0.0` (FastMCP включён). Используем layout `src/consult_mcp/` (PEP-621 best practice), Python 3.10+ (нужен `dict[str, ...]` syntax без `__future__`).

CLAUDE.md фиксирует конвенции проекта: 120 char line, async везде где есть I/O, JSON schema через Pydantic, persona-файлы как markdown, размер LOC модуля ≤ 200, log на Python `logging` модуле, без структурированного логирования в MVP.

Также добавляем CI baseline: `.github/workflows/ci.yml` с двумя job — lint (ruff) и test (pytest -m "not smoke" на python 3.10/3.11/3.12). Smoke-тесты не запускаются в CI потому что зависят от установленных CLI на runner'е.

## Acceptance Criteria

- [x] Файл `pyproject.toml` содержит `[project]` с `name="consult-mcp"`, `version="0.1.0"`, `requires-python=">=3.10"`, dependencies `["mcp>=1.0.0", "pyyaml>=6.0"]`
- [x] `pyproject.toml` содержит `[project.optional-dependencies]` с `dev = ["pytest>=8.0", "pytest-asyncio>=0.23", "ruff>=0.5", "mypy>=1.10"]`
- [x] `pyproject.toml` содержит секцию `[project.scripts]` с `consult-mcp = "consult_mcp.server:main"`
- [x] `pyproject.toml` содержит `[tool.setuptools.packages.find]` с `where = ["src"]` или эквивалент через hatchling
- [x] `pyproject.toml` содержит `[tool.ruff]` с `target-version = "py310"`, `line-length = 120`
- [x] `pyproject.toml` содержит `[tool.mypy]` с `python_version = "3.10"`, `strict = false`, `ignore_missing_imports = true`
- [x] `pyproject.toml` содержит `[tool.pytest.ini_options]` с `markers = ["smoke: real CLI smoke tests", "slow: long-running tests"]`, `asyncio_mode = "auto"`
- [x] Файл `LICENSE` содержит текст MIT License с copyright `2026, <author placeholder>`
- [x] Файл `.gitignore` исключает `__pycache__/`, `*.pyc`, `.venv/`, `dist/`, `*.egg-info/`, `.pytest_cache/`, `.mypy_cache/`, `.ruff_cache/`
- [x] `README.md` содержит заголовок проекта, краткое описание (1 параграф), плейсхолдер раздела Installation
- [x] `CLAUDE.md` фиксирует 5 конвенций: line length, async I/O, persona format, log mechanism, LOC budget per module
- [x] Файл `src/consult_mcp/__init__.py` существует и определяет `__version__ = "0.1.0"`
- [x] Файл `.github/workflows/ci.yml` определяет два job: lint (ruff check + ruff format --check) и test (pytest -m "not smoke" на Python 3.10/3.11/3.12 matrix)
- [x] Команда `python -m pip install -e ".[dev]"` в репо проходит без ошибок (smoke check установки)
- [x] Команда `ruff check src/` после установки проходит без warnings (на пустом коде)

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | pyproject.toml |
| Создать  | LICENSE |
| Создать  | .gitignore |
| Создать  | README.md |
| Создать  | CLAUDE.md |
| Создать  | src/consult_mcp/__init__.py |
| Создать  | .github/workflows/ci.yml |

## Проверка

1. `python -m pip install -e .` в корне репо — выходит с кодом 0, без warnings о missing fields
2. `python -c "import consult_mcp; print(consult_mcp.__version__)"` — выводит `0.1.0`
3. `which consult-mcp` (или `Get-Command consult-mcp` в PowerShell) — находит исполняемый shim
4. `git status` после установки — `dist/`, `*.egg-info/` не появляются как untracked (есть в `.gitignore`)
