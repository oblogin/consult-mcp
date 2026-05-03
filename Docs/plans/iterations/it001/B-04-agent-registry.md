---
title: "B-04: Agent registry & overrides"
task_id: "B-04"
block: "B — CLI agent core"
iteration: "IT-001"
status: done
priority: Must
assignee: "programmer"
depends_on: [B-02, B-03]
blocks: [D-02, D-03]
estimated_size: S
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it001
  - agents
---

# B-04: Agent registry & overrides

> Блок: [[it001-mvp-consult#Блок B CLI agent core|B — CLI agent core]]

## Описание

Singleton registry который при старте сервера загружает все доступные конфиги CLI-агентов и предоставляет lookup по имени. Источники в порядке приоритета:

1. **Built-in**: `src/consult_mcp/conf/*.json` через `importlib.resources` (шипятся в пакете)
2. **User override**: `~/.consult-mcp/agents/*.json` (если файл с тем же `name` есть — заменяет built-in)
3. **Project override** (на будущее, не в MVP): `<cwd>/.consult-mcp/agents/*.json`

Resolve `agent_class` из строки в JSON через `importlib.import_module` + `getattr`. Это даёт возможность пользователю писать свои CLI-агенты в отдельных пакетах если потребуется.

API:
```python
class AgentRegistry:
    @classmethod
    def load(cls) -> "AgentRegistry": ...           # init from disk
    def get(self, name: str) -> BaseCLIAgent: ...   # lookup, raises KeyError
    def names(self) -> list[str]: ...               # all registered
    def reload(self) -> None: ...                   # re-scan dirs
```

Фабрика — `AgentRegistry._instantiate(config: dict) -> BaseCLIAgent` — резолвит `agent_class` через importlib и инстанцирует с параметрами из конфига.

## Acceptance Criteria

- [x] Файл `src/consult_mcp/agents/registry.py` содержит класс `AgentRegistry`
- [x] `AgentRegistry.load()` сканирует `importlib.resources.files("consult_mcp") / "conf"` и `Path.home() / ".consult-mcp" / "agents"`
- [x] User-override файлы с тем же `name` заменяют built-in (последний выигрывает)
- [x] `AgentRegistry.get(name)` возвращает уже инстанцированный `BaseCLIAgent`-subclass; raises `KeyError` если имя неизвестно
- [x] `AgentRegistry.names()` возвращает отсортированный list имён всех зарегистрированных агентов
- [x] `_instantiate(config)` использует `importlib.import_module` + `getattr` для резолва `agent_class` строки
- [x] Если `agent_class` не резолвится — raise `ValueError` с понятным сообщением (файл и причина)
- [x] Если JSON malformed — log warning + skip файл (не падать на старте сервера из-за одного broken config)
- [x] `agents/__init__.py` экспортирует `AgentRegistry`

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/agents/registry.py |
| Изменить | src/consult_mcp/agents/__init__.py |

## Проверка

1. `python -c "from consult_mcp.agents import AgentRegistry; r = AgentRegistry.load(); print(r.names())"` — выводит `['claude', 'codex', 'gemini']`
2. `python -c "from consult_mcp.agents import AgentRegistry; r = AgentRegistry.load(); print(type(r.get('claude')).__name__)"` — выводит `ClaudeAgent`
3. Создать `~/.consult-mcp/agents/test.json` с полным валидным конфигом → `AgentRegistry.load().names()` теперь содержит `'test'`
4. Положить malformed JSON в `~/.consult-mcp/agents/broken.json` → `load()` логирует warning, broken не появляется в `names()`, остальные агенты доступны
