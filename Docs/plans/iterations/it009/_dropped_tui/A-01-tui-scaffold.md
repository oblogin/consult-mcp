---
title: "A-01: TUI scaffold + entry point + optional dep"
task_id: "A-01"
block: "A — TUI viewer"
iteration: "IT-009"
status: pending
priority: Must
assignee: "programmer"
depends_on: []
blocks: [A-02]
estimated_size: S
date_created: "2026-05-03"
date_completed: ""
tags:
  - it009
  - tui
---

# A-01: TUI scaffold + entry point + optional dep

> Блок: [[it009-web-ui#Блок A TUI viewer|A — TUI viewer]]

## Описание

`src/consult_mcp/ui/` модуль + subcommand `consult-mcp tui`. Subcommand доступен только если `rich` установлен (через `pip install consult-mcp[tui]`). При отсутствии — friendly error message.

CLI parsing через argparse subparsers — extends existing entry-point.

## Acceptance Criteria

- [ ] Файл `src/consult_mcp/ui/__init__.py` создан
- [ ] Файл `src/consult_mcp/ui/app.py` содержит `run_tui()` entry function
- [ ] `pyproject.toml` добавляет `[project.optional-dependencies] tui = ["rich>=13.0"]`
- [ ] `pyproject.toml` bump `version = "0.9.0"`
- [ ] Existing `consult-mcp` entry point теперь поддерживает subcommands (`consult-mcp` без args = MCP server, `consult-mcp tui` = TUI)
- [ ] Если rich не установлен и пользователь вызвал `consult-mcp tui` — error message "Install with: pip install consult-mcp[tui]"
- [ ] При установке `pip install -e ".[tui]"` команда `consult-mcp tui` запускает stub TUI ("Hello from TUI" placeholder)

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/ui/__init__.py |
| Создать  | src/consult_mcp/ui/app.py |
| Изменить | src/consult_mcp/server.py (subparsers in main) |
| Изменить | pyproject.toml |
| Изменить | src/consult_mcp/__init__.py (__version__) |

## Проверка

1. Без `[tui]`: `consult-mcp tui` → ImportError caught → "install with [tui]" hint
2. С `[tui]`: `consult-mcp tui` → выводит placeholder, exit 0
3. `consult-mcp` без args продолжает работать как MCP server (backward compat)
