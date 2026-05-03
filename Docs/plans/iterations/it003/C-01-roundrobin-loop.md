---
title: "C-01: Round-robin core loop"
task_id: "C-01"
block: "C — Round-robin loop"
iteration: "IT-003"
status: done
priority: Must
assignee: "programmer"
depends_on: [A-03, B-01, B-02]
blocks: [D-01]
estimated_size: M
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it003
  - loop
---

# C-01: Round-robin core loop

> Блок: [[it003-debate-async#Блок C Round-robin loop|C — Round-robin loop]]

## Описание

Главная корутина `run_debate_loop(state: DebateState) -> None` — крутит round-robin до termination. Это сердце debate-системы.

Алгоритм (из MultiAgentTools.cpp, упрощённый):
```python
async def run_debate_loop(state: DebateState) -> None:
    state.state = "running"
    cancel_snapshot = state.cancel_generation_at_start
    cancel_reg = CancellationRegistry.get()

    try:
        for turn_idx in range(state.max_turns):
            if cancel_reg.is_cancelled_since(state.id, cancel_snapshot):
                state.terminated_by = "cancel"
                break

            # pick next live speaker (skip slots that errored)
            speaker_idx = _pick_next_speaker(state)
            if speaker_idx is None:
                state.terminated_by = "all_slots_down"
                break
            state.rotation_cursor = (speaker_idx + 1) % len(state.agents)

            # build prompt with truncated history (C-02)
            prompt = build_turn_prompt(state, speaker_idx, turn_idx)

            # invoke agent
            try:
                result = await _AGENTS.get(state.agents[speaker_idx]).run(
                    prompt, system_prompt=_PERSONAS.get(state.persona).system_prompt,
                    timeout=state.timeout_seconds_per_turn)
                turn = DebateTurn(
                    index=turn_idx, role=state.agents[speaker_idx],
                    speaker_idx=speaker_idx, response=result.content,
                    duration_seconds=result.duration_seconds, succeeded=True)
            except CLIAgentError as e:
                turn = DebateTurn(
                    index=turn_idx, role=state.agents[speaker_idx],
                    speaker_idx=speaker_idx, response="",
                    duration_seconds=0.0, succeeded=False, error=str(e))
                state.slot_down[speaker_idx] = True

            state.transcript.append(turn)

            # cancel-after-turn check
            if cancel_reg.is_cancelled_since(state.id, cancel_snapshot):
                state.terminated_by = "cancel"
                break

            if not turn.succeeded:
                continue

            # soft termination via Terminator tree
            term_state = TerminationState(
                turns_completed=len(state.transcript),
                max_turns=state.max_turns,
                last_response_done=is_done_marker_present(turn.response))
            if state.terminator.evaluate(term_state):
                state.terminated_by = "done" if term_state.last_response_done else "max_turns"
                break

        else:
            # for-loop without break — max_turns hit
            state.terminated_by = "max_turns"

        state.state = "completed" if state.terminated_by != "all_slots_down" else "error"
    except asyncio.CancelledError:
        state.state = "cancelled"
        state.terminated_by = "cancel"
        raise
    except Exception as e:
        state.state = "error"
        state.error_message = str(e)
        log.exception("debate loop error for %s", state.id)
    finally:
        state.finished_at = datetime.utcnow()
        # archive (E-02 helper)
        await archive_save(state)
```

`_pick_next_speaker(state)` — крутит rotation cursor по `slot_down`, возвращает первый живой index, либо None если все упали.

`build_turn_prompt(state, speaker_idx, turn_idx)` — делегируется в C-02 (history truncation).

## Acceptance Criteria

- [x] Файл `src/consult_mcp/debate/loop.py` содержит функцию `run_debate_loop(state: DebateState) -> None`
- [x] Loop корректно обрабатывает все 5 hard termination путей: max_turns, done, cancel, all_slots_down, error
- [x] Cancel проверяется ДО turn (между turns) и ПОСЛЕ turn (между finish и next start)
- [x] При CLI error на turn — `slot_down[idx]=True`, turn записан с `succeeded=False`, цикл продолжается
- [x] Если все agents упали — `terminated_by="all_slots_down"`, `state="error"` (не "completed")
- [x] `asyncio.CancelledError` корректно обработана — устанавливает `state="cancelled"`, `terminated_by="cancel"`, re-raise
- [x] При выходе из loop — finish_at заполнен, archive_save вызван (через E-02)
- [x] Soft termination через Terminator tree (B-01) работает — `done` или `max_turns` правильно ставятся
- [x] Helper `_pick_next_speaker(state)` в том же файле, возвращает int или None
- [x] Логирование: `"debate {id}: turn {N}/{M} speaker={role} succeeded={bool} duration={T}s"`

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/debate/loop.py |

## Проверка

1. Unit test с mocked agents (returns fixed responses) — loop корректно отрабатывает 3 turns и завершается на max_turns
2. Unit test с DONE в response второго turn — loop останавливается на turn 2, `terminated_by="done"`
3. Unit test с external cancel через CancellationRegistry.request_cancel — loop ловит и завершается с `terminated_by="cancel"`
4. Unit test с агентом который всегда raises CLIAgentError — после `len(agents)` failed turns → `all_slots_down`
