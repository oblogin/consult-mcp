---
title: "A-03: Structured findings parser"
task_id: "A-03"
block: "A — codereview tool"
iteration: "IT-002"
status: done
priority: Must
assignee: "programmer"
depends_on: [A-01, A-02]
blocks: [D-01]
estimated_size: S
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it002
  - parser
---

# A-03: Structured findings parser

> Блок: [[it002-specialized-tools#Блок A codereview tool|A — codereview tool]]

## Описание

Парсер для извлечения structured findings из markdown/JSON ответа агента. Persona "reviewer" инструктирует возвращать JSON-блок типа:
```json
{
  "summary": "Found 3 issues",
  "findings": [
    {"severity": "high", "location": "src/foo.py:42", "title": "SQL injection", "description": "..."},
    {"severity": "low", "location": "src/foo.py:78", "title": "Magic number", "description": "..."}
  ]
}
```

`parse_findings(text: str) -> dict | None`:
1. Ищет JSON-блок в тексте: ```json ... ``` fence или первый top-level `{`/`}`
2. Парсит через `json.loads`. На JSONDecodeError → fallback regex (см. ниже)
3. Валидирует наличие ключа `findings` (массив). Каждый item должен иметь `severity` и `description`. Остальные поля опциональны.
4. Нормализует severity к `["critical","high","medium","low","info"]`. Неизвестные → `"info"`.
5. Возвращает `{"summary": ..., "findings": [...]}`. Если парсить не удалось — `None`.

В `codereview` дополняем каждый review: если `parse_findings(response)` вернул не-None — добавляем поле `findings` в review, если None — добавляем `findings_parse_error: true` в metadata (но review остаётся success — raw text доступен в response).

Fallback regex: ищем строки вида `[CRITICAL]`, `[HIGH]`, `**Severity: high**` и собирает их как list of dicts с `severity` и `description=line`. Простая эвристика, не идеальная.

## Acceptance Criteria

- [x] Файл `src/consult_mcp/tools/codereview.py` содержит функцию `parse_findings(text: str) -> dict | None`
- [x] Парсер распознаёт ```json ... ``` fenced block
- [x] Парсер распознаёт inline JSON (текст начинается с `{`)
- [x] Валидные findings имеют ключ `findings` массив, каждый с `severity` и `description`
- [x] Severity нормализуется к canonical set; неизвестные → `info`
- [x] Невалидный JSON → fallback regex для `[SEVERITY]` или `**severity:**` строк
- [x] Fallback regex возвращает minimal findings — каждая строка как один finding с `severity` и `description=full line`
- [x] Если ни JSON ни regex ничего не нашли → return `None`
- [x] `codereview` интегрирует парсер: успешный parse → `review.findings = [...]`, неудачный → `review.metadata.findings_parse_error = true`
- [x] Unit tests: 5 кейсов — fenced JSON, inline JSON, malformed JSON + regex fallback, no findings text, unknown severity normalization

## Файлы

| Действие | Путь |
|----------|------|
| Изменить | src/consult_mcp/tools/codereview.py |
| Изменить | tests/test__common.py (или test_codereview.py) |

## Проверка

1. `pytest tests/test_codereview.py -v` — 5 тестов passed
2. Real codereview run → каждый review содержит либо `findings` (если парсер сработал), либо `metadata.findings_parse_error=true` + raw response
3. Severity normalization: вход `"SEVERE"` → выход `"info"` (unknown), вход `"critical"` → `"critical"`
