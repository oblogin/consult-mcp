---
title: "B-01: BaseCLIAgent + AgentOutput"
task_id: "B-01"
block: "B — CLI agent core"
iteration: "IT-001"
status: done
priority: Must
assignee: "programmer"
depends_on: [A-01]
blocks: [B-02, B-04, D-02]
estimated_size: M
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it001
  - agents
---

# B-01: BaseCLIAgent + AgentOutput

> Блок: [[it001-mvp-consult#Блок B CLI agent core|B — CLI agent core]]

## Описание

Базовый async-класс для запуска CLI-subprocess. Это ядро всей системы — `consult` и `consult_parallel` дёргают его через `agent_registry`. Заимствуем паттерн `pal-mcp-server/clink/agents/base.py` (см. `C:/Users/oblog/dev/consult-mcp-research/pal-mcp-server/clink/agents/base.py`), упрощаем под наш scope.

`BaseCLIAgent.run(prompt, system_prompt=None, timeout=None)`:
1. Резолвит executable через `shutil.which()` (Windows-friendly)
2. Строит command list: `[exe, *internal_args, *config_args]` + субклассо-специфичные дополнения (например, Claude добавляет `--append-system-prompt <text>`)
3. Запускает `asyncio.create_subprocess_exec(*cmd, stdin=PIPE, stdout=PIPE, stderr=PIPE)`
4. Шлёт prompt через `process.communicate(prompt.encode("utf-8"))` под `asyncio.wait_for(timeout)`
5. На timeout — `process.kill()`, raise `CLIAgentError("timed_out")`
6. На non-zero return code — вызывает hook `_recover_from_error(...)`, если он вернул AgentOutput — успех; иначе raise
7. На success — возвращает `AgentOutput(content, returncode, stdout, stderr, duration_seconds, sanitized_command)`

`AgentOutput` — dataclass с полями: `content: str`, `returncode: int`, `stdout: str`, `stderr: str`, `duration_seconds: float`, `sanitized_command: list[str]`. `content` — это финальный текст ответа агента (после возможного парсинга stdout, например JSONL extraction для Codex).

`CLIAgentError(RuntimeError)` — кастомная ошибка с полями `returncode`, `stdout`, `stderr` для удобной обработки в tools.

**Recovery hook contract**: `_recover_from_error(returncode, stdout, stderr) -> str | None` возвращает либо строку `content` (recovery succeeded — `run()` сам построит финальный AgentOutput с этим content + правильными duration/command), либо `None` (recovery declined — обычная error path). Это упрощает контракт — субклассы не обязаны конструировать AgentOutput с placeholder'ами для duration/command, только parsed content.

## Acceptance Criteria

- [x] Файл `src/consult_mcp/agents/base.py` содержит класс `BaseCLIAgent`
- [x] `BaseCLIAgent.__init__(self, name: str, command: list[str], internal_args: list[str], timeout_seconds: float = 120.0)` сохраняет параметры
- [x] Метод `async def run(self, prompt: str, system_prompt: str | None = None, timeout: float | None = None) -> AgentOutput` существует
- [x] `run()` использует `shutil.which()` для резолва первого элемента command, raise `CLIAgentError` если не найден
- [x] `run()` создаёт subprocess через `asyncio.create_subprocess_exec` с `stdin=PIPE, stdout=PIPE, stderr=PIPE`
- [x] Prompt передаётся в subprocess через `process.communicate(prompt.encode("utf-8"))`
- [x] Timeout оборачивается в `asyncio.wait_for(...)`, на TimeoutError вызывается `process.kill()` + `await process.communicate()` для дренажа
- [x] При timeout raise `CLIAgentError` с `returncode=None`, message содержит "timed out after Xs"
- [x] При non-zero returncode вызывается `_recover_from_error(returncode, stdout, stderr) -> str | None` (default returns None — субклассы переопределяют)
- [x] Если recovery вернул `str` — `run()` строит финальный `AgentOutput(content=recovered_str, returncode=...,  ...)` сам; иначе raise `CLIAgentError`
- [x] Recovery hook **не** обязан возвращать дополнительные поля — только распарсенный content
- [x] `AgentOutput` — dataclass с полями: `content`, `returncode`, `stdout`, `stderr`, `duration_seconds`, `sanitized_command`
- [x] `CLIAgentError(RuntimeError)` имеет конструктор с keyword args `returncode`, `stdout`, `stderr`
- [x] Логирование через `logging.getLogger(f"consult_mcp.agents.{name}")` на DEBUG level — sanitized command, duration

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/agents/__init__.py |
| Создать  | src/consult_mcp/agents/base.py |

## Детали

```python
# src/consult_mcp/agents/base.py
from __future__ import annotations
import asyncio, logging, shutil, time
from dataclasses import dataclass

@dataclass
class AgentOutput:
    content: str
    returncode: int
    stdout: str
    stderr: str
    duration_seconds: float
    sanitized_command: list[str]

class CLIAgentError(RuntimeError):
    def __init__(self, message: str, *, returncode: int | None = None,
                 stdout: str = "", stderr: str = ""):
        super().__init__(message)
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr

class BaseCLIAgent:
    def __init__(self, name: str, command: list[str],
                 internal_args: list[str] | None = None,
                 timeout_seconds: float = 120.0):
        self.name = name
        self.command = command
        self.internal_args = list(internal_args or [])
        self.timeout_seconds = timeout_seconds
        self._log = logging.getLogger(f"consult_mcp.agents.{name}")

    async def run(self, prompt: str, system_prompt: str | None = None,
                  timeout: float | None = None) -> AgentOutput:
        cmd = self._build_command(system_prompt)
        exe = shutil.which(cmd[0])
        if exe is None:
            raise CLIAgentError(f"Executable '{cmd[0]}' not found in PATH")
        cmd[0] = exe
        sanitized = list(cmd)
        effective_timeout = timeout or self.timeout_seconds

        start = time.monotonic()
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(prompt.encode("utf-8")),
                timeout=effective_timeout,
            )
        except asyncio.TimeoutError:
            proc.kill()
            await proc.communicate()
            raise CLIAgentError(
                f"CLI '{self.name}' timed out after {effective_timeout}s",
                returncode=None,
            )

        duration = time.monotonic() - start
        out = stdout.decode("utf-8", errors="replace")
        err = stderr.decode("utf-8", errors="replace")
        rc = proc.returncode or 0

        if rc != 0:
            recovered_content = self._recover_from_error(rc, out, err)
            if recovered_content is not None:
                return AgentOutput(
                    content=recovered_content, returncode=rc,
                    stdout=out, stderr=err,
                    duration_seconds=duration, sanitized_command=sanitized,
                )
            raise CLIAgentError(
                f"CLI '{self.name}' exited with status {rc}",
                returncode=rc, stdout=out, stderr=err,
            )

        content = self._parse_content(out, err)
        return AgentOutput(
            content=content, returncode=rc, stdout=out, stderr=err,
            duration_seconds=duration, sanitized_command=sanitized,
        )

    def _build_command(self, system_prompt: str | None) -> list[str]:
        return [*self.command, *self.internal_args]

    def _parse_content(self, stdout: str, stderr: str) -> str:
        return stdout.strip()

    def _recover_from_error(self, returncode: int, stdout: str,
                            stderr: str) -> str | None:
        return None
```

Субклассы (B-02) переопределяют `_build_command` (Claude добавляет `--append-system-prompt`), `_parse_content` (Codex парсит JSONL), `_recover_from_error` (Gemini парсит JSON error из stderr и возвращает извлечённый message string).

## Проверка

1. `python -c "from consult_mcp.agents.base import BaseCLIAgent, AgentOutput, CLIAgentError; print('ok')"` — без ImportError
2. Юнит-тест: `BaseCLIAgent("echo", ["cmd", "/c", "echo"]).run("hello")` (Windows) — возвращает `AgentOutput` с `content="hello"` (или "echo hello")
3. Юнит-тест: вызов с timeout=0.001 на медленной команде — raise `CLIAgentError` с `returncode=None`
4. Юнит-тест: вызов с несуществующим executable — raise `CLIAgentError` с message "not found in PATH"
