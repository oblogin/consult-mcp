---
title: "D-01: FastMCP server skeleton"
task_id: "D-01"
block: "D — MCP tools"
iteration: "IT-001"
status: done
priority: Must
assignee: "programmer"
depends_on: [A-01, A-02]
blocks: [D-02, D-03]
estimated_size: S
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it001
  - mcp
---

# D-01: FastMCP server skeleton

> Блок: [[it001-mvp-consult#Блок D MCP tools|D — MCP tools]]

## Описание

Расширяем stub из A-02 до полноценного FastMCP-сервера. На этом этапе — без tools (они добавляются в D-02, D-03), но с правильным wiring:

- Создаётся `FastMCP("consult-mcp")` инстанс на module-level (`mcp = FastMCP(...)`) — чтобы можно было импортировать в `tools/*.py` и регистрировать декораторы
- `main()` вызывает `_setup_logging()` (берёт level из env `CONSULT_MCP_LOG`, default INFO) и `mcp.run(transport="stdio")`
- Регистрируются tools через side-effect import (`from . import tools` в server.py)
- В `tools/__init__.py` импортируем все tool-файлы — каждый из них использует `from consult_mcp.server import mcp` и `@mcp.tool()` декоратор

Логирование: `logging.basicConfig(stream=sys.stderr, ...)` — критично для MCP, потому что stdout зарезервирован под JSON-RPC frames. Все логи на stderr.

Также инициализируем глобальные синглтоны `AgentRegistry.load()` и `PersonaRegistry.load()` при старте — кешируются на uptime сервера.

## Acceptance Criteria

- [x] `src/consult_mcp/server.py` создаёт `mcp = FastMCP("consult-mcp")` на module level
- [x] `main()` вызывает `_setup_logging()` и `mcp.run(transport="stdio")`
- [x] `_setup_logging()` пишет на `sys.stderr`, формат `%(asctime)s %(levelname)s %(name)s: %(message)s`, level из `os.getenv("CONSULT_MCP_LOG", "INFO")`
- [x] `main()` инициализирует `_AGENTS = AgentRegistry.load()` и `_PERSONAS = PersonaRegistry.load()` ДО `mcp.run()`
- [x] Эти глобалы доступны для tools через `from consult_mcp.server import _AGENTS, _PERSONAS`
- [x] `from . import tools` (импорт в server.py) триггерит регистрацию всех `@mcp.tool()` через side-effects
- [x] Файл `src/consult_mcp/tools/__init__.py` импортирует все tool-модули (`from . import consult, consult_parallel`) — даже если они ещё не существуют, оставить TODO comment
- [x] При старте сервера в stderr идёт лог `"consult-mcp 0.1.0 starting (agents=N, personas=M)"`
- [x] Если `_AGENTS.load()` или `_PERSONAS.load()` raise — сервер падает с понятной ошибкой и exit code 1

## Файлы

| Действие | Путь |
|----------|------|
| Изменить | src/consult_mcp/server.py |
| Создать  | src/consult_mcp/tools/__init__.py |

## Проверка

1. `consult-mcp` запускается без ошибок, в stderr — лог "starting (agents=3, personas=5)"
2. MCP initialize handshake возвращает корректный response (см. A-02 проверка)
3. После initialize: `tools/list` запрос возвращает пустой список (D-02, D-03 ещё не сделаны)
4. Установить `CONSULT_MCP_LOG=DEBUG` — детальные логи появляются в stderr
