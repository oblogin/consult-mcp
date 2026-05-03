---
title: "D-02: consult tool"
task_id: "D-02"
block: "D — MCP tools"
iteration: "IT-001"
status: done
priority: Must
assignee: "programmer"
depends_on: [B-04, C-02, D-01]
blocks: [E-01]
estimated_size: M
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it001
  - mcp
---

# D-02: consult tool

> Блок: [[it001-mvp-consult#Блок D MCP tools|D — MCP tools]]

## Описание

Главный MCP-инструмент — синхронная консультация одного агента. Подпись:

```python
@mcp.tool()
async def consult(
    agent: str,
    prompt: str,
    persona: str = "default",
    timeout_seconds: float | None = None,
) -> dict:
    """Send a prompt to one CLI agent and return its response."""
```

Workflow:
1. Резолвим `agent` через `_AGENTS.get(agent)` — KeyError если не найден → возвращаем error dict
2. Резолвим `persona` через `_PERSONAS.get(persona)` — fallback на "default" если не найден (warning log)
3. Вызываем `await agent_instance.run(prompt=prompt, system_prompt=persona.system_prompt, timeout=timeout_seconds)`
4. На `CLIAgentError` — оборачиваем в error dict с `status="error"`, `error.type`, `error.message`, `error.returncode?`
5. На success — возвращаем `{"status": "success", "agent": name, "persona": persona_name, "response": output.content, "metadata": {"duration_seconds": ..., "returncode": ...}}`

Описание tool в docstring должно быть достаточно для AI-клиента чтобы понять когда вызывать: какие агенты доступны (берём из `_AGENTS.names()`), какие персоны (берём из `_PERSONAS.descriptions()`).

JSON Schema автоматически генерируется FastMCP из аннотаций типов. Pydantic-модели для return value — опционально (FastMCP принимает dict).

## Acceptance Criteria

- [x] Файл `src/consult_mcp/tools/consult.py` содержит async function `consult` с декоратором `@mcp.tool()`
- [x] Сигнатура: `consult(agent: str, prompt: str, persona: str = "default", timeout_seconds: float | None = None) -> dict`
- [x] Docstring описывает назначение + перечисляет доступных агентов и персон (динамически или текстом)
- [x] Невалидный `agent` → return `{"status":"error","error":{"type":"unknown_agent","message":"Available: [...]"}}` (НЕ raise)
- [x] Невалидный `persona` → log warning, fallback на "default", continue (success path)
- [x] `CLIAgentError(timeout)` → return `{"status":"error","error":{"type":"timeout","message":...,"timeout_seconds":...}}`
- [x] `CLIAgentError(non-zero rc)` → return `{"status":"error","error":{"type":"cli_error","message":...,"returncode":...,"stderr_excerpt":<first 500 chars>}}`
- [x] Success → return `{"status":"success","agent":...,"persona":...,"response":...,"metadata":{"duration_seconds":...,"returncode":0}}`
- [x] Логирование на INFO: `"consult: agent=X persona=Y prompt_len=N → status=Z duration=Ts"` (без самого prompt'а — privacy)
- [x] Все exceptions кроме `CLIAgentError` ловятся и возвращаются как `{"status":"error","error":{"type":"internal","message":...}}` — сервер не должен падать из-за одного broken вызова

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/tools/consult.py |
| Изменить | src/consult_mcp/tools/__init__.py |

## Детали

```python
# src/consult_mcp/tools/consult.py
import logging
from consult_mcp.server import mcp, _AGENTS, _PERSONAS
from consult_mcp.agents.base import CLIAgentError

log = logging.getLogger(__name__)

@mcp.tool()
async def consult(agent: str, prompt: str, persona: str = "default",
                  timeout_seconds: float | None = None) -> dict:
    """Send a prompt to one CLI agent (claude/codex/gemini) and return its response.

    Use cases:
    - Quick second opinion on an idea or design
    - Ask a specific model for its take on a problem
    - Get help from an agent specialized via persona

    Available agents: claude, codex, gemini.
    Available personas: default, architect, reviewer, researcher, coder.
    """
    if agent not in _AGENTS.names():
        return {
            "status": "error",
            "error": {
                "type": "unknown_agent",
                "message": f"Unknown agent '{agent}'. Available: {_AGENTS.names()}",
            },
        }

    try:
        persona_obj = _PERSONAS.get(persona)
    except KeyError:
        log.warning("Unknown persona '%s', falling back to 'default'", persona)
        persona_obj = _PERSONAS.get("default")

    log.info("consult: agent=%s persona=%s prompt_len=%d", agent, persona_obj.name, len(prompt))

    try:
        out = await _AGENTS.get(agent).run(
            prompt=prompt,
            system_prompt=persona_obj.system_prompt,
            timeout=timeout_seconds,
        )
    except CLIAgentError as e:
        err_type = "timeout" if e.returncode is None else "cli_error"
        return {
            "status": "error",
            "agent": agent,
            "error": {
                "type": err_type,
                "message": str(e),
                "returncode": e.returncode,
                "stderr_excerpt": e.stderr[:500] if e.stderr else "",
            },
        }
    except Exception as e:
        log.exception("Unexpected error in consult")
        return {
            "status": "error",
            "agent": agent,
            "error": {"type": "internal", "message": str(e)},
        }

    return {
        "status": "success",
        "agent": agent,
        "persona": persona_obj.name,
        "response": out.content,
        "metadata": {
            "duration_seconds": round(out.duration_seconds, 3),
            "returncode": out.returncode,
        },
    }
```

## Проверка

1. После старта сервера: `tools/list` JSON-RPC возвращает запись с name="consult", полная schema
2. Реальный вызов `consult(agent="gemini", prompt="What is 2+2?")` возвращает success с непустым response
3. Вызов `consult(agent="nonexistent", prompt="x")` → response с `status="error"`, `type="unknown_agent"`
4. Вызов `consult(agent="claude", prompt="x", persona="undefined")` → success (fallback на default), warning в stderr
5. Вызов с timeout=0.001 → response с `status="error"`, `type="timeout"`
