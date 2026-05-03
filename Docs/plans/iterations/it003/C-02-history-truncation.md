---
title: "C-02: History truncation strategy"
task_id: "C-02"
block: "C — Round-robin loop"
iteration: "IT-003"
status: done
priority: Should
assignee: "programmer"
depends_on: [C-01]
blocks: []
estimated_size: S
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it003
  - prompt
---

# C-02: History truncation strategy

> Блок: [[it003-debate-async#Блок C Round-robin loop|C — Round-robin loop]]

## Описание

`build_turn_prompt(state, speaker_idx, turn_idx) -> str` — собирает prompt для текущего speaker'а с урезанной историей.

Стратегия (из MultiAgentTools.cpp): первый turn (load-bearing framing) всегда сохраняется + последние `history_window-1` turns. Промежуточные omitted с маркером `[... K earlier turns omitted ...]`.

```python
def build_turn_prompt(state: DebateState, speaker_idx: int, turn_idx: int) -> str:
    parts = [
        f"## Topic\n{state.topic}\n\n",
    ]

    if state.transcript:
        parts.append("## Conversation so far\n")
        N = len(state.transcript)
        W = state.history_window
        if N <= W:
            shown = state.transcript
            omitted_count = 0
        else:
            shown = [state.transcript[0]] + state.transcript[-(W-1):]
            omitted_count = N - W

        for i, turn in enumerate(shown):
            parts.append(
                f"\n### Turn {turn.index + 1} — {turn.role}\n"
                f"{turn.response if turn.response else '(no response)'}\n"
            )
            if omitted_count > 0 and i == 0:
                parts.append(f"\n*[... {omitted_count} earlier turn{'s' if omitted_count > 1 else ''} omitted ...]*\n")
        parts.append("\n")

    parts.append(
        f"## Your turn (Turn {turn_idx + 1} of up to {state.max_turns}, role={state.agents[speaker_idx]})\n"
        f"Contribute your perspective. Stay focused on the topic. "
        f"If you believe the discussion has converged and no further turns are needed, "
        f"end your message with the literal token DONE."
    )

    return "".join(parts)
```

## Acceptance Criteria

- [x] Функция `build_turn_prompt` существует в `src/consult_mcp/debate/loop.py` (или отдельный helper file)
- [x] Empty transcript → prompt только с topic + "your turn" — без "## Conversation so far"
- [x] Transcript size <= history_window → все turns показаны
- [x] Transcript size > history_window → первый + последние (W-1), маркер omitted
- [x] Маркер форматируется правильно: 1 turn → "1 earlier turn omitted", >1 → "K earlier turns omitted"
- [x] Failed turns показываются как "(no response)"
- [x] Final section включает "Turn X of Y" + DONE инструкцию
- [x] Unit test: 4 кейса — empty, =W, > W, faled-turn-mixed

## Файлы

| Действие | Путь |
|----------|------|
| Изменить | src/consult_mcp/debate/loop.py |

## Проверка

1. `python -m pytest tests/test_loop.py::test_build_prompt -v` — 4 теста passed
2. Manual: build_turn_prompt с 10 turns и history_window=8 — видим turn 1 + 7 последних + omitted маркер
