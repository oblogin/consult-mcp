---
title: "B-01: Boolean tree terminator"
task_id: "B-01"
block: "B — Termination logic"
iteration: "IT-003"
status: done
priority: Must
assignee: "programmer"
depends_on: [A-01, B-02]
blocks: [C-01]
estimated_size: M
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it003
  - termination
---

# B-01: Boolean tree terminator

> Блок: [[it003-debate-async#Блок B Termination logic|B — Termination logic]]

## Описание

Boolean tree который описывает условие soft-termination для round-robin loop. Заимствуется напрямую из `MultiAgentTools.cpp:823-1018` (FCrewTerminator).

```python
class TerminationState:
    turns_completed: int
    max_turns: int
    last_response_done: bool   # last turn содержал DONE word-boundary
    # extension points (future):
    # consensus_reached: bool
    # stale_detected: bool

@dataclass
class Terminator:
    op: str   # "leaf_max_turns" | "leaf_done" | "and" | "or" | "not" | "always_false"
    children: list["Terminator"]

    def evaluate(self, state: TerminationState) -> bool: ...
```

API:
```python
def parse_terminator(spec: str | dict) -> Terminator:
    """Parse spec (preset string or JSON dict) to Terminator tree.

    Presets:
        "any" → Or(LeafMaxTurns, LeafDone)            (default)
        "max_turns_only" → LeafMaxTurns
        "done_only" → LeafDone

    JSON: {"and": [...]}, {"or": [...]}, {"not": ...} с leaves "max_turns"/"done"
    """
```

Hard terminations (max_turns hard cap, cancel, all_slots_down, error) НЕ управляются деревом — они hard. Дерево контролирует только soft early-stop (DONE-маркер и комбинации).

## Acceptance Criteria

- [x] Файл `src/consult_mcp/debate/terminator.py` содержит классы `Terminator`, `TerminationState`
- [x] `parse_terminator("any")` возвращает `Or(LeafMaxTurns, LeafDone)`
- [x] `parse_terminator("max_turns_only")` → `LeafMaxTurns`
- [x] `parse_terminator("done_only")` → `LeafDone`
- [x] `parse_terminator({"and": ["max_turns", "done"]})` → `And([LeafMaxTurns, LeafDone])`
- [x] `parse_terminator({"not": "done"})` → `Not(LeafDone)`
- [x] `parse_terminator({"or": [{"and": [...]}, "max_turns"]})` — рекурсивный парс
- [x] Unknown leaf → raise `ValueError("Unknown terminator leaf '...'")`
- [x] Глубина > 16 → raise `ValueError("nested too deep")`
- [x] `Terminator.evaluate(TerminationState(turns_completed=5, max_turns=5, last_response_done=False))` для preset "any" → `True` (max_turns hit)
- [x] Unit tests: 8 кейсов — все presets, JSON dict, depth limit, unknown leaf

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/debate/terminator.py |

## Детали

```python
# evaluate logic
def evaluate(self, state: TerminationState) -> bool:
    if self.op == "leaf_max_turns":
        return state.turns_completed >= state.max_turns
    if self.op == "leaf_done":
        return state.last_response_done
    if self.op == "always_false":
        return False
    if self.op == "and":
        return bool(self.children) and all(c.evaluate(state) for c in self.children)
    if self.op == "or":
        return any(c.evaluate(state) for c in self.children)
    if self.op == "not":
        return bool(self.children) and not self.children[0].evaluate(state)
    return False
```

## Проверка

1. `python -m pytest tests/test_terminator.py -v` — 8 тестов passed
2. parse_terminator("invalid_preset") → ValueError
3. parse_terminator({"or": [{"and": [...]}]*17}) → depth ValueError
