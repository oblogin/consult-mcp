---
title: "B-02: challenge tool"
task_id: "B-02"
block: "B — consensus + challenge"
iteration: "IT-002"
status: done
priority: Should
assignee: "programmer"
depends_on: [A-01, B-03]
blocks: [D-01]
estimated_size: S
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it002
  - challenge
---

# B-02: challenge tool

> Блок: [[it002-specialized-tools#Блок B consensus + challenge|B — consensus + challenge]]

## Описание

Anti-sycophancy single-agent тул. Передаёт claim агенту с persona "skeptic" (B-03), prompt инструктирует найти слабые места и возражения.

Подпись:
```python
@mcp.tool()
async def challenge(
    agent: str,
    claim: str,
    timeout_seconds: float | None = None,
) -> dict:
    """Push back on a claim — agent with skeptic persona finds counter-arguments."""
```

Простой workflow — обёртка над `run_with_persona` с фиксированной persona "skeptic". Persona override запрещён (это специализированный тул, иначе теряет смысл — см. decision #6 в overview).

Prompt: `f"## Claim\n{claim}\n\n## Task\nPush back on this claim. Find weaknesses, edge cases, counter-arguments. Don't reflexively agree."`

Возвращает: `{status, agent, response, metadata}` или error dict (как `consult`).

## Acceptance Criteria

- [x] Файл `src/consult_mcp/tools/challenge.py` содержит `@mcp.tool()` функцию `challenge`
- [x] Сигнатура: `challenge(agent: str, claim: str, timeout_seconds: float | None = None) -> dict`
- [x] Persona всегда "skeptic" (хардкод, нельзя override)
- [x] Если в registry нет persona "skeptic" → error type=missing_persona (sanity check на startup invariant)
- [x] Prompt содержит фразу про "push back" и "don't reflexively agree"
- [x] Использует `run_with_persona` из `_common.py`
- [x] Логирование: `"challenge: agent=X claim_len=N → status=Y"`
- [x] Docstring коротко описывает use case (anti-sycophancy)

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/tools/challenge.py |
| Изменить | src/consult_mcp/tools/__init__.py |

## Проверка

1. `tools/list` → запись challenge
2. `challenge(agent="claude", claim="GAS is always the right choice for any inventory system")` → ответ содержит counter-arguments / drawbacks
3. Сравнение: тот же claim через `consult(agent="claude", prompt=claim, persona="default")` обычно получает agreement; через `challenge` — pushback (manual quality check)
