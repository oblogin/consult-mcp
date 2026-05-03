---
title: "A-02: codereview tool"
task_id: "A-02"
block: "A — codereview tool"
iteration: "IT-002"
status: done
priority: Must
assignee: "programmer"
depends_on: [A-01]
blocks: [A-03, D-01]
estimated_size: M
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it002
  - codereview
---

# A-02: codereview tool

> Блок: [[it002-specialized-tools#Блок A codereview tool|A — codereview tool]]

## Описание

MCP-tool `codereview` — централный use case "Claude написал → Codex+Gemini ревьюят". Загружает файлы, отдаёт N агентам параллельно с persona "reviewer", возвращает per-agent ответы (парсинг findings — A-03).

Подпись:
```python
@mcp.tool()
async def codereview(
    agents: list[str],
    files: list[str],
    focus: str = "",
    timeout_seconds: float | None = None,
) -> dict:
    """Cross-agent code review: send files to multiple CLI agents."""
```

Workflow:
1. Валидация: `agents` непустой, `files` непустой, все файлы существуют
2. `_load_files_into_prompt(files)` — собирает контент в один prompt
3. Префиксим: `f"# Code review request\n\nFocus: {focus or 'general quality and bugs'}\n\n## Files\n\n{file_content}\n\n## Task\nReview the above files and respond with severity-tagged findings."`
4. `run_parallel(agents, prompt, persona="reviewer", timeout=...)` — все агенты параллельно
5. Для каждого ответа — попытка `parse_findings(content)` (A-03 даст). На этом этапе возвращаем raw string + metadata.
6. Top-level result: `{status, reviews: [{agent, status, response, findings?, metadata, error?}], summary: {total, succeeded, failed, max_duration_seconds}}`

Persona "reviewer" уже инструктирует возвращать findings в JSON-формате (см. IT-001/C-02). Здесь мы просто доверяем что агент следует prompt'у.

## Acceptance Criteria

- [x] Файл `src/consult_mcp/tools/codereview.py` содержит `@mcp.tool()` функцию `codereview`
- [x] Сигнатура: `codereview(agents: list[str], files: list[str], focus: str = "", timeout_seconds: float | None = None) -> dict`
- [x] Пустой `agents` или `files` → return `{"status":"error","error":{"type":"empty_input",...}}`
- [x] Любой файл не существует → return `{"status":"error","error":{"type":"file_not_found","path":...}}`
- [x] Файлы превышают лимит из A-01 → return `{"status":"error","error":{"type":"file_too_large"|"total_too_large",...}}`
- [x] Используется `load_files_into_prompt` из `_common.py` (без дублирования логики)
- [x] Используется `run_parallel` из `_common.py`
- [x] `focus` инжектится в prompt; пустой `focus` → fallback "general quality and bugs"
- [x] Persona всегда "reviewer" (хардкод — это специализированный тул)
- [x] Top-level `status`: success если все агенты succeeded, partial если 0<failed<total, error если все failed или validation
- [x] Per-agent `findings` поле — пока null (заполняется в A-03 через `parse_findings`)
- [x] Логирование: `"codereview: agents=[X,Y,Z] files=[...] focus='...' → succeeded=K failed=M"`

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/tools/codereview.py |
| Изменить | src/consult_mcp/tools/__init__.py |

## Детали

```python
# src/consult_mcp/tools/codereview.py
from consult_mcp.server import mcp
from ._common import load_files_into_prompt, run_parallel

@mcp.tool()
async def codereview(agents: list[str], files: list[str],
                     focus: str = "",
                     timeout_seconds: float | None = None) -> dict:
    """Cross-agent code review.

    Pattern: 'Claude implemented → Codex and Gemini review the code'.
    Sends file contents to N agents in parallel with reviewer persona.
    Each agent returns severity-tagged findings.
    """
    if not agents:
        return {"status": "error",
                "error": {"type": "empty_input", "message": "agents[] required"}}
    if not files:
        return {"status": "error",
                "error": {"type": "empty_input", "message": "files[] required"}}

    try:
        file_content = load_files_into_prompt(files)
    except FileNotFoundError as e:
        return {"status": "error",
                "error": {"type": "file_not_found", "path": str(e)}}
    except ValueError as e:
        return {"status": "error",
                "error": {"type": str(e), "message": str(e)}}

    focus_text = focus or "general quality and bugs"
    prompt = (
        f"# Code review request\n\n"
        f"Focus: {focus_text}\n\n"
        f"## Files\n\n{file_content}\n\n"
        f"## Task\nReview the above files and respond with severity-tagged findings."
    )

    results = await run_parallel(agents, prompt, persona_name="reviewer",
                                 timeout=timeout_seconds)
    succeeded = sum(1 for r in results if r["status"] == "success")
    if succeeded == len(results):
        status = "success"
    elif succeeded == 0:
        status = "error"
    else:
        status = "partial"

    return {
        "status": status,
        "reviews": results,
        "summary": {
            "total": len(results),
            "succeeded": succeeded,
            "failed": len(results) - succeeded,
            "max_duration_seconds": max((r.get("metadata", {}).get("duration_seconds", 0.0) for r in results), default=0.0),
        },
    }
```

## Проверка

1. `tools/list` → запись codereview с правильной schema
2. `codereview(agents=["gemini"], files=["README.md"], focus="readability")` → status=success, 1 review
3. `codereview(agents=[], files=["x"])` → status=error, type=empty_input
4. `codereview(agents=["claude"], files=["nonexistent.py"])` → status=error, type=file_not_found
