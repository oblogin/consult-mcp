---
title: "D-03: consult_parallel tool"
task_id: "D-03"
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

# D-03: consult_parallel tool

> Блок: [[it001-mvp-consult#Блок D MCP tools|D — MCP tools]]

## Описание

Fan-out: один prompt → N агентов одновременно. Возвращает массив с per-agent результатами. Используется для cross-validation (твой сценарий "Claude Code написал → Codex+Gemini ревьюят").

Подпись:
```python
@mcp.tool()
async def consult_parallel(
    agents: list[str],
    prompt: str,
    persona: str = "default",
    timeout_seconds: float | None = None,
) -> dict:
    """Send the same prompt to multiple CLI agents in parallel."""
```

Реализация — простой `asyncio.gather(...)` с `return_exceptions=True`. Каждый агент в своей задаче. Wall time = max(latency); не sum.

Если в `agents` есть дубликаты (например `["claude", "claude"]` чтобы получить два независимых ответа от одной модели) — это валидный use case (variant prompts), пропускаем.

Per-agent результат:
```python
{
    "agent": "claude",
    "status": "success" | "error",
    "response"?: "...",
    "error"?: {"type":..., "message":..., "returncode":...},
    "duration_seconds": ...,
}
```

Top-level результат:
```python
{
    "status": "success" | "partial" | "error",   # success если все ОК, partial если хоть один error, error если все
    "responses": [...],
    "summary": {
        "total": N,
        "succeeded": K,
        "failed": N-K,
        "max_duration_seconds": ...,
    },
}
```

Валидация: пустой `agents` → error. Все имена должны быть валидными (или валидные минимум — failed validation отдельные записи).

## Acceptance Criteria

- [x] Файл `src/consult_mcp/tools/consult_parallel.py` содержит async function `consult_parallel` с `@mcp.tool()`
- [x] Сигнатура: `consult_parallel(agents: list[str], prompt: str, persona: str = "default", timeout_seconds: float | None = None) -> dict`
- [x] Пустой `agents` → return `{"status":"error","error":{"type":"empty_agents","message":...}}`
- [x] Дубликаты в `agents` НЕ deduplicated — каждый запускается независимо (variant prompts use case)
- [x] Реализация — `asyncio.gather(*[_run_one(a, ...) for a in agents], return_exceptions=True)`
- [x] `_run_one()` — внутренний хелпер аналогичный `consult` но возвращающий per-agent dict
- [x] Невалидный agent в массиве → его запись `{"agent":..., "status":"error", "error":{"type":"unknown_agent",...}}` (остальные продолжают)
- [x] Top-level `status`: `"success"` если все succeeded, `"partial"` если 0 < failed < total, `"error"` если все failed
- [x] `summary.max_duration_seconds` = max из per-agent durations (для сравнения с consult)
- [x] Логирование: `"consult_parallel: agents=[X,Y,Z] persona=P → succeeded=K failed=M wall_time=Ts"`

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/tools/consult_parallel.py |
| Изменить | src/consult_mcp/tools/__init__.py |

## Детали

```python
# src/consult_mcp/tools/consult_parallel.py
import asyncio, logging, time
from consult_mcp.server import mcp, _AGENTS, _PERSONAS
from consult_mcp.agents.base import CLIAgentError

log = logging.getLogger(__name__)

async def _run_one(agent_name: str, prompt: str, persona_obj, timeout: float | None) -> dict:
    if agent_name not in _AGENTS.names():
        return {"agent": agent_name, "status": "error",
                "error": {"type": "unknown_agent",
                          "message": f"Available: {_AGENTS.names()}"}}
    start = time.monotonic()
    try:
        out = await _AGENTS.get(agent_name).run(
            prompt=prompt, system_prompt=persona_obj.system_prompt, timeout=timeout)
    except CLIAgentError as e:
        return {"agent": agent_name, "status": "error",
                "duration_seconds": round(time.monotonic() - start, 3),
                "error": {"type": "timeout" if e.returncode is None else "cli_error",
                          "message": str(e), "returncode": e.returncode,
                          "stderr_excerpt": e.stderr[:500] if e.stderr else ""}}
    return {"agent": agent_name, "status": "success",
            "response": out.content,
            "duration_seconds": round(out.duration_seconds, 3)}

@mcp.tool()
async def consult_parallel(agents: list[str], prompt: str,
                            persona: str = "default",
                            timeout_seconds: float | None = None) -> dict:
    """Fan-out the same prompt to multiple CLI agents in parallel.

    Use cases:
    - Cross-validate: ask claude, codex, and gemini the same question
    - Variant generation: pass ["claude", "claude"] for two independent responses
    - Collect diverse perspectives on a design or claim

    Wall time = max(per-agent latency), not sum.
    """
    if not agents:
        return {"status": "error",
                "error": {"type": "empty_agents", "message": "agents[] must not be empty"}}

    try:
        persona_obj = _PERSONAS.get(persona)
    except KeyError:
        log.warning("Unknown persona '%s', falling back to 'default'", persona)
        persona_obj = _PERSONAS.get("default")

    log.info("consult_parallel: agents=%s persona=%s", agents, persona_obj.name)

    start = time.monotonic()
    results = await asyncio.gather(
        *[_run_one(a, prompt, persona_obj, timeout_seconds) for a in agents])
    wall = time.monotonic() - start

    succeeded = sum(1 for r in results if r["status"] == "success")
    failed = len(results) - succeeded
    if succeeded == len(results):
        status = "success"
    elif succeeded == 0:
        status = "error"
    else:
        status = "partial"

    return {
        "status": status,
        "responses": results,
        "summary": {
            "total": len(results),
            "succeeded": succeeded,
            "failed": failed,
            "wall_time_seconds": round(wall, 3),
            "max_duration_seconds": max((r.get("duration_seconds", 0.0) for r in results), default=0.0),
        },
    }
```

## Проверка

1. `tools/list` возвращает запись `consult_parallel` с правильной schema (массив строк для agents)
2. Real call `consult_parallel(agents=["claude","gemini"], prompt="2+2?")` — два success ответа, `wall_time` ≈ max(durations), не sum
3. Call с пустым массивом → `status="error"`, `type="empty_agents"`
4. Call с одним невалидным именем `["claude","fake"]` → `status="partial"`, fake элемент с `error.type="unknown_agent"`
5. Call с timeout=0.001 → все три → `status="error"`, каждый с `error.type="timeout"`
6. Дубликат `["claude","claude"]` → два независимых вызова, два разных response (с высокой вероятностью)
