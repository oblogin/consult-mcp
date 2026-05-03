---
title: "B-03: Built-in CLI configs (JSON)"
task_id: "B-03"
block: "B — CLI agent core"
iteration: "IT-001"
status: done
priority: Must
assignee: "programmer"
depends_on: [A-01]
blocks: [B-04]
estimated_size: S
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it001
  - agents
  - config
---

# B-03: Built-in CLI configs (JSON)

> Блок: [[it001-mvp-consult#Блок B CLI agent core|B — CLI agent core]]

## Описание

Три JSON-файла в `src/consult_mcp/conf/` — стандартные параметры запуска для каждого target CLI. Эти конфиги шипятся вместе с пакетом, пользователь может их override через `~/.consult-mcp/agents/*.json` (B-04).

Структура единая для всех:
```json
{
  "name": "claude",
  "command": ["claude"],
  "internal_args": ["--print", "--model", "sonnet"],
  "timeout_seconds": 120,
  "agent_class": "consult_mcp.agents.claude.ClaudeAgent"
}
```

`agent_class` — fully-qualified import path класса (B-04 будет резолвить через `importlib`).

**ВАЖНО**: в IT-001 internal_args содержат **только базовые флаги для non-interactive single-shot режима**. Mutation/permission-bypass флаги (`--permission-mode acceptEdits`, `--dangerously-bypass-approvals-and-sandbox`, `--yolo`) НЕ включены — они переезжают в отдельное поле `mutation_args` в IT-002/C-01 и активируются ТОЛЬКО когда тул `implement` явно запрашивает мутации. Это даёт безопасность по умолчанию: `consult` и `consult_parallel` не могут случайно дать агенту разрешение писать файлы.

Конкретные параметры:
- **claude**: `--print --model sonnet` — non-interactive print mode, без mutation permissions
- **codex**: `exec --json` — non-interactive exec с JSONL output для парсинга. **Без** `--dangerously-bypass-approvals-and-sandbox` — для read-only Q&A одобрений не требуется
- **gemini**: `-p` — non-interactive single-shot mode. **Без** `--yolo` (yolo переезжает в mutation_args)

После задачи `pyproject.toml` должен учитывать что `conf/*.json` — это package data (см. A-01 setuptools.package-data).

## Acceptance Criteria

- [x] Файл `src/consult_mcp/conf/claude.json` содержит ключи: name, command, internal_args, timeout_seconds, agent_class
- [x] `claude.json`: `command=["claude"]`, `internal_args = ["--print", "--model", "sonnet"]` (без mutation flags)
- [x] Файл `src/consult_mcp/conf/codex.json`: `command=["codex"]`, `internal_args = ["exec", "--json"]` (без bypass-approvals)
- [x] Файл `src/consult_mcp/conf/gemini.json`: `command=["gemini"]`, `internal_args = ["-p"]` (без --yolo)
- [x] Ни один из internal_args НЕ содержит mutation/permission-bypass флагов — это инвариант безопасности IT-001 (флаги добавятся в IT-002/C-01 как mutation_args)
- [x] Все три JSON: `agent_class` указывает на правильный импорт-путь (`consult_mcp.agents.claude.ClaudeAgent` и т.д.)
- [x] Все три JSON: `timeout_seconds=120`
- [x] `pyproject.toml` обновлён — `conf/*.json` включены как package data (через `[tool.setuptools.package-data]` или эквивалент)
- [x] После `pip install -e .` файл `src/consult_mcp/conf/claude.json` доступен через `importlib.resources.files("consult_mcp") / "conf/claude.json"`

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/conf/claude.json |
| Создать  | src/consult_mcp/conf/codex.json |
| Создать  | src/consult_mcp/conf/gemini.json |
| Изменить | pyproject.toml |

## Проверка

1. `python -c "import json, importlib.resources; p = importlib.resources.files('consult_mcp') / 'conf/claude.json'; print(json.loads(p.read_text()))"` — выводит словарь с правильными полями
2. Аналогично для `codex.json` и `gemini.json`
3. Все три CLI можно вручную запустить с указанными `internal_args` + stdin prompt — возвращают response (smoke check для проверки что флаги корректны)
