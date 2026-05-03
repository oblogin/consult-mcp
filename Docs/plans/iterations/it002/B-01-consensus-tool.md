---
title: "B-01: consensus tool"
task_id: "B-01"
block: "B — consensus + challenge"
iteration: "IT-002"
status: done
priority: Must
assignee: "programmer"
depends_on: [A-01]
blocks: [D-01]
estimated_size: M
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it002
  - consensus
---

# B-01: consensus tool

> Блок: [[it002-specialized-tools#Блок B consensus + challenge|B — consensus + challenge]]

## Описание

Multi-agent verdict со stance assignment. Pattern из Zen MCP. Отличие от `consult_parallel`: stance-инструкции в prompt (один агент аргументирует "за", другой "против", третий нейтрально), и наличие финального synthesis.

Подпись:
```python
@mcp.tool()
async def consensus(
    agents: list[str],
    question: str,
    stances: list[str] | None = None,
    persona: str = "default",
    synthesizer: str | None = None,
    timeout_seconds: float | None = None,
) -> dict:
    """Multi-agent verdict with optional stance assignment + synthesis."""
```

Workflow:
1. Валидация: `agents` непустой; если `stances` указан — длина = `len(agents)`; каждый stance из `{"for","against","neutral"}`
2. Для каждого `(agent, stance)` строим персональный prompt:
   - stance="for" → префикс `"You are arguing FOR the proposition. Focus on supporting evidence and benefits.\n\n"`
   - stance="against" → префикс `"You are arguing AGAINST. Focus on counter-evidence, risks, drawbacks.\n\n"`
   - stance="neutral" → префикс `"Provide a balanced analysis covering both pros and cons.\n\n"`
   - Если `stances` не задан — без префикса (просто прямой вопрос)
3. Параллельный запуск через `run_parallel` (но с разными prompts на каждого — нужна модификация: либо передавать список prompt'ов, либо построить вручную)
4. После сбора N ответов — если `synthesizer` указан, запускаем `consult(synthesizer, build_synthesis_prompt(question, results))` для финального verdict. Иначе верним без synthesis.
5. Top-level result: `{status, votes: [{agent, stance, response, ...}], synthesis?: {...}, summary: {...}}`

Synthesis prompt: `f"## Question\n{question}\n\n## Agent responses\n\n{format_votes(results)}\n\n## Task\nSynthesize a verdict from these responses. Highlight agreements and disagreements."`

## Acceptance Criteria

- [x] Файл `src/consult_mcp/tools/consensus.py` содержит `@mcp.tool()` функцию `consensus`
- [x] Сигнатура соответствует описанию
- [x] Валидация: пустой `agents` → error type=empty_input
- [x] Если `stances` задан и длина != `len(agents)` → error type=stances_mismatch
- [x] Любой stance не из `{for, against, neutral}` → error type=invalid_stance
- [x] Каждому агенту инжектится правильный stance prefix
- [x] Без stances — все агенты получают одинаковый prompt
- [x] Параллельный запуск (wall_time = max, не sum) — используем asyncio.gather внутри (можем добавить `run_parallel_with_per_agent_prompts` в `_common.py` или inline)
- [x] Если `synthesizer` указан — после голосов запускаем дополнительный consult; результат в `synthesis` поле
- [x] Top-level `status`: success/partial/error по той же логике что consult_parallel
- [x] Unit test: stance validation, prompt building (правильный prefix для каждого stance)

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/tools/consensus.py |
| Изменить | src/consult_mcp/tools/__init__.py |
| Изменить | src/consult_mcp/tools/_common.py (если нужен новый helper) |

## Проверка

1. `tools/list` → запись consensus
2. `consensus(agents=["claude","gemini"], question="Should we use GAS for inventory?", stances=["for","against"])` → 2 голоса с противоположной аргументацией
3. `consensus(agents=["claude","codex","gemini"], question="...", synthesizer="claude")` → 3 голоса + synthesis от Claude
4. `consensus(agents=["claude"], stances=["unknown"])` → error type=invalid_stance
