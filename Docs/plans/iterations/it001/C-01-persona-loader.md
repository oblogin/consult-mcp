---
title: "C-01: Persona loader"
task_id: "C-01"
block: "C — Persona system"
iteration: "IT-001"
status: done
priority: Must
assignee: "programmer"
depends_on: [A-01]
blocks: [C-02, D-02]
estimated_size: S
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it001
  - personas
---

# C-01: Persona loader

> Блок: [[it001-mvp-consult#Блок C Persona system|C — Persona system]]

## Описание

Загрузчик markdown-файлов с персонами. Структура файла:
```markdown
---
name: architect
description: Software architect — focuses on design, trade-offs, system structure
---

You are a senior software architect. Your task is to:
1. Analyze the proposed solution
2. Identify architectural trade-offs
...
```

Frontmatter (YAML) обязателен с полями `name`, `description`. Тело markdown — это финальный system prompt который инжектируется в CLI-агент.

Источники аналогично B-04:
1. Built-in: `src/consult_mcp/personas/*.md`
2. User override: `~/.consult-mcp/personas/*.md`

API:
```python
class Persona:
    name: str
    description: str
    system_prompt: str

class PersonaRegistry:
    @classmethod
    def load(cls) -> "PersonaRegistry": ...
    def get(self, name: str) -> Persona: ...        # raises KeyError
    def names(self) -> list[str]: ...
    def descriptions(self) -> dict[str, str]: ...   # для help в tool docs
```

Используем `pyyaml` (добавлен в IT-001/A-01 dependencies) — split по `---\n` границам для извлечения frontmatter, потом `yaml.safe_load(frontmatter_text)`. Это устойчиво к URL'ам в значениях, кавычкам, специальным символам, multiline строкам — фишкам которые ломают наивный key:value parser.

## Acceptance Criteria

- [x] Файл `src/consult_mcp/personas/__init__.py` (или `_loader.py`) содержит классы `Persona` (dataclass) и `PersonaRegistry`
- [x] `Persona` имеет поля `name: str`, `description: str`, `system_prompt: str`
- [x] `_parse_persona_file(path)` извлекает frontmatter между `---\n...---\n` и тело после второго `---`
- [x] Frontmatter парсится через `yaml.safe_load()` (поддержка URLs, кавычек, special chars в значениях)
- [x] `yaml.YAMLError` при парсинге → log warning + skip файл (не падать на startup из-за одного broken файла)
- [x] Если frontmatter отсутствует или нет полей `name`/`description` — log warning + skip файл
- [x] `PersonaRegistry.load()` сканирует built-in каталог + user override; user override с тем же `name` побеждает
- [x] `get(name)` возвращает `Persona`; raise `KeyError` если не найден
- [x] `descriptions()` возвращает `dict[name → description]` для использования в tool schema
- [x] Если в built-in каталоге нет ни одной валидной persona на момент `load()` — raise `RuntimeError` (это инвариант — packaging broken)
- [x] `pyproject.toml` включает `personas/*.md` в package data

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/personas/__init__.py |
| Изменить | pyproject.toml |

## Проверка

1. После C-02 (где будут реальные .md): `python -c "from consult_mcp.personas import PersonaRegistry; r = PersonaRegistry.load(); print(r.names())"` — выводит 5 имён
2. Создать `~/.consult-mcp/personas/architect.md` со своим content → `r.get("architect").system_prompt` теперь = пользовательский (override работает)
3. Положить файл без frontmatter — log warning, файл не появляется в `names()`
4. Удалить все built-in файлы (тест) → `load()` raise `RuntimeError`
