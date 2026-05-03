---
title: "A-01: DebateState dataclass"
task_id: "A-01"
block: "A — State + cancellation"
iteration: "IT-003"
status: done
priority: Must
assignee: "programmer"
depends_on: []
blocks: [A-02, A-03, B-01, C-01, D-01, E-01, F-01]
estimated_size: M
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it003
  - state
---

# A-01: DebateState dataclass

> Блок: [[it003-debate-async#Блок A State + cancellation|A — State + cancellation]]

## Описание

Главный data-класс для состояния debate. Содержит все поля needed для round-robin loop, status query, persistence и replay.

```python
@dataclass
class DebateTurn:
    index: int                          # 0-based
    role: str                           # speaker agent name
    speaker_idx: int                    # index into agents list
    response: str                       # agent's full response
    duration_seconds: float
    succeeded: bool
    error: str | None = None

@dataclass
class DebateState:
    id: str                             # uuid hex
    agents: list[str]                   # ordered list of agent names
    topic: str
    persona: str                        # default persona to apply (often "default")
    max_turns: int
    history_window: int
    terminator_spec: str | dict         # raw spec (or "any" preset)
    terminator: "Terminator"            # parsed boolean tree (B-01)

    state: str                          # pending | running | completed | cancelled | error
    started_at: datetime
    finished_at: datetime | None = None
    terminated_by: str | None = None    # max_turns | done | cancel | all_slots_down | error | stale

    transcript: list[DebateTurn] = field(default_factory=list)
    rotation_cursor: int = 0
    slot_down: list[bool] = field(default_factory=list)
    cancel_generation_at_start: int = 0
    error_message: str | None = None
    task_handle: asyncio.Task | None = None  # not serialized
```

Этот класс используется во всём блоке debate. Сериализация для архива — отдельная функция (E-02), которая исключает `task_handle` и сериализует `terminator` как raw spec.

## Acceptance Criteria

- [x] Файл `src/consult_mcp/debate/state.py` содержит классы `DebateTurn` и `DebateState` (dataclass)
- [x] Файл `src/consult_mcp/debate/__init__.py` экспортирует оба
- [x] `DebateState.id` — UUID в hex формате (через `uuid.uuid4().hex`)
- [x] `DebateState.state` enum-strings: `pending|running|completed|cancelled|error`
- [x] `DebateState.terminated_by` enum-strings: `max_turns|done|cancel|all_slots_down|error|stale|None`
- [x] `DebateState.slot_down` инициализируется как `[False] * len(agents)` когда `agents` присвоен
- [x] Метод `DebateState.to_archive_dict() -> dict` возвращает JSON-сериализуемый dict (без `task_handle`, `terminator` как `terminator_spec`)
- [x] Метод `DebateState.from_archive_dict(d) -> DebateState` восстанавливает объект (для replay)
- [x] `pyproject.toml`: `version = "0.3.0"`
- [x] Unit test: создать DebateState → to_archive_dict() → from_archive_dict() → roundtrip

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/debate/__init__.py |
| Создать  | src/consult_mcp/debate/state.py |
| Изменить | pyproject.toml |

## Проверка

1. `python -c "from consult_mcp.debate import DebateState; s = DebateState(id='x', agents=['a','b'], topic='t', persona='default', max_turns=5, history_window=8, terminator_spec='any', terminator=None, state='pending', started_at=__import__('datetime').datetime.utcnow()); print(s)"` — без ошибок
2. Roundtrip test: serialize → deserialize → equal (modulo task_handle/terminator)
3. `pip install -e .` → `consult_mcp.__version__ == "0.3.0"`
