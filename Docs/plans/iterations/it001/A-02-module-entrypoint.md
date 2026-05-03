---
title: "A-02: Module entrypoint stub"
task_id: "A-02"
block: "A — Bootstrap & scaffolding"
iteration: "IT-001"
status: done
priority: Must
assignee: "programmer"
depends_on: [A-01]
blocks: [D-01]
estimated_size: XS
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it001
  - bootstrap
---

# A-02: Module entrypoint stub

> Блок: [[it001-mvp-consult#Блок A Bootstrap & scaffolding|A — Bootstrap & scaffolding]]

## Описание

Минимальный `server.py` с функцией `main()` которая инициализирует FastMCP, регистрирует пустой список tools и запускает stdio-сервер. Это ставит каркас который D-01 наполнит реальной логикой. Также `__main__.py` для поддержки `python -m consult_mcp`.

После выполнения этой задачи запускаемый бинарник `consult-mcp` стартует как валидный MCP server и не падает при `mcp list-tools` — просто отдаёт пустой список. Дальнейшие задачи (D-01..D-03) будут добавлять tools.

## Acceptance Criteria

- [x] Файл `src/consult_mcp/server.py` содержит функцию `main()` без аргументов
- [x] `main()` создаёт `FastMCP("consult-mcp")` инстанс и вызывает `mcp.run(transport="stdio")`
- [x] Файл `src/consult_mcp/__main__.py` импортирует и вызывает `server.main()`
- [x] Команда `consult-mcp` (после `pip install -e .`) запускается без ошибок и блокируется на stdin (signature MCP-сервера)
- [x] Команда `python -m consult_mcp` ведёт себя идентично

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/server.py |
| Создать  | src/consult_mcp/__main__.py |

## Проверка

1. `consult-mcp` в терминале — процесс запущен, не падает, ждёт stdin (Ctrl+C для остановки)
2. `python -m consult_mcp` — то же поведение
3. `echo '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{}}}' | consult-mcp` — отдаёт валидный MCP initialize response
