# CLAUDE.md — consult-mcp project conventions

## Code style

1. **Line length**: 120 символов. Не 80, не 88.
2. **Async I/O**: любая работа с subprocess / файлами / сетью — через `asyncio` (`asyncio.create_subprocess_exec`, `aiofiles` если потребуется). Синхронный I/O допустим только в холодном bootstrap-коде (модульный импорт).
3. **Persona format**: markdown с YAML frontmatter (`name`, `description`, `tags`). Без каких-либо других форматов.
4. **Logging**: стандартный `logging` модуль Python. Без structlog/loguru в MVP. Логгер именуется `logging.getLogger("consult_mcp.<submodule>")`.
5. **LOC budget per module**: ≤ 200 строк (без учёта docstrings и blanks). Если превышаем — разбиваем на подмодули.

## Architecture notes

- Layout: `src/consult_mcp/` (PEP-621 src-layout).
- Зависимости: только `mcp>=1.0.0` в основном пакете. Dev-зависимости в `[project.optional-dependencies].dev`.
- Entry-point: `consult-mcp = "consult_mcp.server:main"`.
- Персоны: built-in в `src/consult_mcp/personas/*.md`, user override в `~/.consult-mcp/personas/*.md`.
- CLI configs: built-in JSON в `src/consult_mcp/conf/*.json`, user override в `~/.consult-mcp/agents/*.json`.

## Testing

- pytest + `pytest-asyncio` (`asyncio_mode = "auto"` в pyproject).
- Smoke-тесты в `tests/test_smoke.py` могут зависеть от наличия CLI на машине — пропускать через `pytest.skip` при отсутствии.

## Plans

Атомарные задачи и обзорные документы итераций — в `Docs/plans/iterations/`. Перед началом работы открой соответствующий `*.md` файл блока/задачи.

## What NOT to do

- Не добавляй HTTP-based LLM провайдеров — мы CLI-only. Это архитектурный выбор, не недоделка.
- Не добавляй mutation/permission-bypass флаги (`--permission-mode acceptEdits`, `--yolo`, `--dangerously-bypass-approvals-and-sandbox`) в `internal_args` CLI конфигов в IT-001. Эти флаги переезжают в `mutation_args` в IT-002/C-01 и активируются ТОЛЬКО для тула `implement`. Это инвариант безопасности: `consult` и `consult_parallel` не могут случайно дать агенту разрешение писать файлы.
- Не используй sync subprocess (`subprocess.run`, `os.system`) в production code paths. Только `asyncio.create_subprocess_exec`.
- Не пиши multi-paragraph docstrings на tools — FastMCP использует docstring как описание для AI-клиента, длинные docstrings раздувают context.
- Не выводи логи на stdout — он зарезервирован под MCP JSON-RPC frames. Только `sys.stderr` через `logging`.
