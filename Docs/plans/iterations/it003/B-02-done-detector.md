---
title: "B-02: DONE word-boundary detection"
task_id: "B-02"
block: "B — Termination logic"
iteration: "IT-003"
status: done
priority: Must
assignee: "programmer"
depends_on: []
blocks: [B-01, C-01]
estimated_size: S
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it003
  - termination
---

# B-02: DONE word-boundary detection

> Блок: [[it003-debate-async#Блок B Termination logic|B — Termination logic]]

## Описание

Утилита `is_done_marker_present(text: str, scan_tail: int = 200) -> bool`. Проверяет последние `scan_tail` символов на наличие самостоятельного слова "DONE" (case-insensitive) с word-boundary с обеих сторон. Не должно триггерить на "doneness", "abandoned", "I am done." (с точкой ОК — точка не word-char).

Реализация — простой regex через `re` модуль или ручной word-boundary check (как в C++). Pythonic путь:
```python
import re
DONE_PATTERN = re.compile(r'(?<!\w)DONE(?!\w)', re.IGNORECASE)

def is_done_marker_present(text: str, scan_tail: int = 200) -> bool:
    tail = text[-scan_tail:] if len(text) > scan_tail else text
    return DONE_PATTERN.search(tail) is not None
```

В C++-версии скан был ручным (без regex), но в Python regex с `(?<!\w)` lookbehind/lookahead — clean и быстрый.

## Acceptance Criteria

- [x] Файл `src/consult_mcp/debate/terminator.py` содержит функцию `is_done_marker_present(text: str, scan_tail: int = 200) -> bool`
- [x] `"This is DONE."` → `True`
- [x] `"abandoned"` → `False` (substring, не word boundary)
- [x] `"doneness"` → `False`
- [x] `"I'm done."` → `True` (точка не word char)
- [x] `"done"` (lowercase) → `True` (case-insensitive)
- [x] Длинный текст с DONE в начале и `scan_tail=200` → `False` если DONE дальше первых scan_tail символов от конца
- [x] Unit test: 8 кейсов покрывающих все edge cases выше

## Файлы

| Действие | Путь |
|----------|------|
| Изменить | src/consult_mcp/debate/terminator.py |

## Проверка

1. `python -m pytest tests/test_terminator.py::test_done_detection -v` — passed
2. Quick eval: `from consult_mcp.debate.terminator import is_done_marker_present; print(is_done_marker_present("That's it. DONE"))` → `True`
