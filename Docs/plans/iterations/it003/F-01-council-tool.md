---
title: "F-01: council 3-stage tool"
task_id: "F-01"
block: "F — Council 3-stage"
iteration: "IT-003"
status: done
priority: Must
assignee: "programmer"
depends_on: [A-01]
blocks: [G-01]
estimated_size: M
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it003
  - council
---

# F-01: council 3-stage tool

> Блок: [[it003-debate-async#Блок F Council 3-stage|F — Council 3-stage]]

## Описание

Atomic 3-stage analysis. Один MCP-вызов, синхронный для caller, ~min latency. Паттерн из llm-council-mcp, упрощён под наш registry.

Подпись:
```python
@mcp.tool()
async def council(
    agents: list[str],
    question: str,
    chairman: str | None = None,    # default = first agent
    persona: str = "default",
    timeout_seconds: float | None = None,
) -> dict:
    """3-stage council: independent → cross-rank → synthesis."""
```

Stages:

**Stage 1 — Independent answers (parallel):**
- Каждый из `agents` получает question + system prompt persona
- `asyncio.gather` всех — wall_time = max(per-agent)
- Output: list of `{agent, response}`

**Stage 2 — Cross-rank (parallel, anonymized):**
- Каждый агент получает все ответы из Stage 1, **без указания авторов** (только нумерованные A, B, C, ...)
- Prompt: `"Rank the following responses by quality. Output JSON array of indices in best-to-worst order with brief justifications."`
- Каждый возвращает свой ranking
- Output: list of `{agent, rankings: [{idx, justification}]}`

**Stage 3 — Synthesis (single agent):**
- `chairman` (default = `agents[0]`) получает question + Stage 1 responses + Stage 2 rankings
- Prompt: `"You are the Chairman. Based on the council's responses and their rankings, synthesize a final verdict."`
- Output: `{chairman: name, synthesis: text}`

Top-level return: `{stage1: [...], stage2: [...], stage3: {...}, summary: {...}}`.

## Acceptance Criteria

- [x] Файл `src/consult_mcp/tools/council.py` содержит `@mcp.tool()` функцию `council`
- [x] Сигнатура соответствует описанию
- [x] Валидация: `agents` 2-6, все известны
- [x] `chairman` если задан — должен быть в registry (не обязательно в `agents`); default = `agents[0]`
- [x] Stage 1 — parallel, gather через `asyncio.gather`
- [x] Stage 2 — анонимизация: ответы Stage 1 представлены как "Response A", "Response B" (без agent names)
- [x] Stage 2 — каждый агент видит ВСЕ ответы (включая свой) — но не знает что свой
- [x] Stage 2 ranking parsing — fuzzy (raw text) с попыткой JSON parse, не fail-fast если parse не удался
- [x] Каждая Stage 2 запись содержит `parse_status: "json"|"fuzzy"|"unparseable"` для прозрачности
- [x] Если ВСЕ Stage 2 rankings unparseable → Chairman всё равно вызывается, но в Stage 3 prompt добавляется warning: `"Note: rankings from Stage 2 may be informal/unstructured — use them as qualitative signals, not strict order."`
- [x] Stage 3 — Chairman видит все Stage 1 + 2 (raw text если parse failed), выдаёт synthesis
- [x] Top-level result содержит все 3 stages в полной форме + поле `stage2_parse_summary: {json: K, fuzzy: M, unparseable: N}`
- [x] Если хоть один stage 1 ответ failed — продолжаем с остальными; если все failed — return error
- [x] Логирование per-stage: `"council stage1: agents=X succeeded=Y"`, etc.

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/tools/council.py |
| Изменить | src/consult_mcp/tools/__init__.py |

## Проверка

1. Real `council(agents=["claude","codex","gemini"], question="Should we use GAS for inventory?")` — возвращает 3 stage results, total latency ~5-10 min
2. Stage 1 ответы непустые, разные между агентами
3. Stage 2 rankings содержат references к "Response A/B/C", не к agent names
4. Stage 3 synthesis ссылается на points из Stage 1 — coherent verdict
5. `council(agents=["claude"])` → error invalid_agents_count (нужно >= 2)
