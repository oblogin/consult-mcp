---
title: "A-00: FastMCP Context behavior spike"
task_id: "A-00"
block: "A — FastMCP Context integration"
iteration: "IT-008"
status: done
priority: Must
assignee: "programmer"
depends_on: []
blocks: [A-01, A-02, B-01]
estimated_size: XS
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it008
  - spike
  - research
---

# A-00: FastMCP Context behavior spike

> Блок: [[it008-streaming#Блок A FastMCP Context integration|A — FastMCP Context integration]]

## Описание

**Зачем добавлено:** ревью совета (claude+codex+gemini, 2026-05-03) выделило 3 неопределённости поведения FastMCP `Context`, без которых план IT-008 написан в воздухе:

1. Что возвращает `ctx.report_progress(...)` если клиент **не передал** `progressToken` в `_meta`?
2. Что происходит при `report_progress` **после disconnect** клиента — exception, hang, или silent return?
3. Сбрасывает ли progress notification **client read timeout** (CC/Cursor/Claude Desktop)? Если нет — `debate_run` для длинных (>60s) дебатов фундаментально не работает.

**Без эмпирических ответов** на эти 3 вопроса A-02 / B-01 / C-01 будут писаться через догадки, и реальное поведение проявится только у пользователей. Этот спайк-таск фиксирует contract до старта реализации.

## Acceptance Criteria

- [ ] Создан минимальный probe-tool `tools/_spike_progress.py` (временный, удалится после spike): принимает `iterations: int`, спит N секунд между итерациями, на каждой вызывает `ctx.report_progress(i, iterations)` и `ctx.info(...)`. Время сна выбирается чтобы покрыть >60s в одном вызове
- [ ] **Probe 1 — без progressToken:** вызвать probe-tool через примитивный MCP client (или mcp inspector) без passing `_meta.progressToken`. Зафиксировать в `Docs/fastmcp-streaming-contract.md`:
  - report_progress возвращает / бросает / ignores?
  - есть ли способ детектировать «client doesn't support progress» без try/except?
- [ ] **Probe 2 — disconnect mid-stream:** запустить probe-tool с `iterations=20, sleep=5s`, через 30 секунд **убить MCP клиент**. Зафиксировать:
  - report_progress на следующей итерации — exception/hang/silent?
  - server task continues или exits?
  - есть ли утечка task'ов?
- [ ] **Probe 3 — long-running with Claude Code:** вызвать probe-tool с total runtime ~3 минуты (i.e. `iterations=18, sleep=10s`) из реального CC. Зафиксировать:
  - получает ли CC progress notifications визуально?
  - срабатывает ли read timeout (часто 60s у многих MCP клиентов) и обрывает ли вызов?
  - если timeout есть — после какого периода тишины (t-since-last-progress vs t-since-call-start)?
  - сбрасывает ли progress notification таймер (как `keep-alive`), или таймер абсолютный
- [ ] Результаты в `Docs/fastmcp-streaming-contract.md` с **датой проведения spike** и **версиями** FastMCP / mcp / CC
- [ ] Документ содержит готовое решение для bridge helper (A-02): код-snippet «как safe-wrap report_progress» (с timeout / flag-after-first-error / без)
- [ ] Если **Probe 3 показал client read timeout < expected debate runtime** → секция «Implications» в документе с рекомендацией: либо ограничить `debate_run` коротким `max_turns`, либо переключиться на keep-alive heartbeat, либо отказаться от `debate_run` в пользу улучшенного `debate_status`. Этот вывод **обязательно влияет на overview IT-008** (см. блок «Принятые решения»)

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/tools/_spike_progress.py (temporary) |
| Создать  | Docs/fastmcp-streaming-contract.md |
| Изменить | Docs/plans/iterations/it008-streaming.md (если spike меняет архитектурные решения) |

## Проверка

1. `Docs/fastmcp-streaming-contract.md` существует, содержит результаты 3 probes с конкретными ответами (не предположениями)
2. После A-00 один из участников IT-008 (или сам автор) **читает документ и подтверждает** что A-02/B-01/C-01 acceptance criteria соответствуют реальному контракту
3. Если client read timeout < 90s — план IT-008 пересматривается ДО старта A-01 (возможно отказ от `debate_run` целиком)
