---
title: "C-01: Mutating runner extension"
task_id: "C-01"
block: "C — implement tool"
iteration: "IT-002"
status: done
priority: Must
assignee: "programmer"
depends_on: [A-01]
blocks: [C-02]
estimated_size: M
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it002
  - implement
---

# C-01: Mutating runner extension

> Блок: [[it002-specialized-tools#Блок C implement tool|C — implement tool]]

## Описание

Добавляем в `BaseCLIAgent.run()` опциональный параметр `cwd` и флаг `allow_mutations`. По умолчанию (как в IT-001) `cwd=None` (=server cwd), `allow_mutations=False`. Когда `implement` тул вызывает агента — передаёт `cwd=base_path` и `allow_mutations=True`.

`allow_mutations=True` сигнал что агент может писать файлы. Само по себе ничего не ломает (CLI и так может писать в свой cwd), но включает дополнительные shell-флаги в субклассах:
- `ClaudeAgent`: добавляет `--permission-mode acceptEdits` если ещё не было; уже есть в conf → noop
- `CodexAgent`: добавляет `--full-auto` поверх `exec --json`
- `GeminiAgent`: уже использует `--yolo` → noop

Альтернатива: всегда включать mutation-флаги, но это плохо — `consult` НЕ должен модифицировать файлы (в IT-001 conflate'ились).

Изменения в `BaseCLIAgent.__init__`: добавляем поле `mutation_args: list[str]` (читается из JSON config). В `run()` если `allow_mutations=True` — добавляем `mutation_args` к command.

JSON конфиги (B-03 IT-001) обновляются: `mutation_args` поле для каждого агента.

## Acceptance Criteria

- [x] `BaseCLIAgent.__init__` принимает новый параметр `mutation_args: list[str] | None = None`
- [x] `BaseCLIAgent.run` принимает новые параметры: `cwd: str | None = None`, `allow_mutations: bool = False`
- [x] Если `cwd` указан — передаётся в `asyncio.create_subprocess_exec(..., cwd=cwd)`
- [x] Если `allow_mutations=True` — `mutation_args` добавляются к command
- [x] `AgentRegistry._instantiate` читает `mutation_args` из JSON config (опционально, default `[]`)
- [x] `conf/claude.json`: `mutation_args = ["--permission-mode", "acceptEdits"]`
- [x] `conf/codex.json`: `mutation_args = ["--dangerously-bypass-approvals-and-sandbox"]` (Codex `--full-auto` mode конфликтует с `--json`; используем bypass approvals)
- [x] `conf/gemini.json`: `mutation_args = ["--yolo"]` (yolo переехал из internal_args в IT-001/B-03 в mutation_args)
- [x] Backward compatibility: `consult` и `consult_parallel` (IT-001) НЕ передают `allow_mutations` — поведение не меняется
- [x] Backward compat test: `pytest tests/test_smoke.py -m smoke -v` (IT-001 smoke tests) проходит после IT-002/C-01 — base case `consult` всё ещё работает с обновлёнными конфигами без mutation
- [x] Unit test: `BaseCLIAgent("test", ..., mutation_args=["--mutate"]).run("x", allow_mutations=True)` — sanitized command содержит `--mutate`

## Файлы

| Действие | Путь |
|----------|------|
| Изменить | src/consult_mcp/agents/base.py |
| Изменить | src/consult_mcp/agents/registry.py |
| Изменить | src/consult_mcp/conf/claude.json |
| Изменить | src/consult_mcp/conf/codex.json |
| Изменить | src/consult_mcp/conf/gemini.json |

## Проверка

1. Существующие IT-001 тесты passed (backward compat)
2. Unit test: agent с mutation_args, вызов с `allow_mutations=False` — флаги не появляются в command
3. Unit test: тот же агент с `allow_mutations=True` — флаги в command
4. Real test: `_AGENTS.get("codex").run("write 'hi' to test.txt", cwd="/tmp/test", allow_mutations=True)` — файл `/tmp/test/test.txt` создан
