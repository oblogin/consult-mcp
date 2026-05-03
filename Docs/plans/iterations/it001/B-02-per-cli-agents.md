---
title: "B-02: Claude/Codex/Gemini agents"
task_id: "B-02"
block: "B — CLI agent core"
iteration: "IT-001"
status: done
priority: Must
assignee: "programmer"
depends_on: [B-01]
blocks: [B-04, D-02]
estimated_size: M
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it001
  - agents
---

# B-02: Claude/Codex/Gemini agents

> Блок: [[it001-mvp-consult#Блок B CLI agent core|B — CLI agent core]]

## Описание

Три субкласса `BaseCLIAgent` для специфичной логики каждой CLI. Различия минимальны но критичны:

**ClaudeAgent** — переопределяет `_build_command` чтобы инжектировать `--append-system-prompt <text>` когда передан `system_prompt`. Также добавляет recovery hook: Claude при не-фатальной ошибке возвращает рабочий текст в stdout, надо его принять как success.

**CodexAgent** — `_parse_content` извлекает финальный assistant message из JSONL-stream (флаг `--json` включён в config). Стандартный формат Codex: `{"type": "message", "role": "assistant", "content": [...]}` каждой строкой. Парсим — берём последнее message с role=assistant. Recovery hook аналогичен Claude.

**GeminiAgent** — recovery hook парсит структурированный JSON-error из stderr (Gemini пишет `{"error": {"code": ..., "message": ...}}` в stderr при tool failures). Если JSON парсится — возвращаем `AgentOutput` с `content = "Gemini error: <message>"`. Иначе пускаем error дальше.

Каждый класс имеет docstring со ссылкой на CLI документацию и комментарий про gotchas (например, Codex `--json` режим даёт JSONL stream, Gemini `-p` это non-interactive single-shot, `--yolo` НЕ нужен для read-only — переехал в IT-002 mutation_args).

## Acceptance Criteria

- [x] Файл `src/consult_mcp/agents/claude.py` содержит класс `ClaudeAgent(BaseCLIAgent)`
- [x] `ClaudeAgent._build_command(system_prompt)` добавляет `["--append-system-prompt", system_prompt]` если `system_prompt is not None`
- [x] `ClaudeAgent._recover_from_error()` возвращает `stdout.strip()` если stdout не пустой и returncode in {1, 130} (graceful exits), иначе None
- [x] Файл `src/consult_mcp/agents/codex.py` содержит класс `CodexAgent(BaseCLIAgent)`
- [x] `CodexAgent._parse_content(stdout, stderr)` парсит JSONL построчно, ищет последнее `{"role":"assistant"}` с `content` массивом, конкатенирует text-блоки
- [x] Если JSONL parse fails — fallback к `stdout.strip()` (не падать)
- [x] `CodexAgent._recover_from_error()` пробует `_parse_content` на partial output, возвращает parsed string если непустой, иначе None
- [x] Файл `src/consult_mcp/agents/gemini.py` содержит класс `GeminiAgent(BaseCLIAgent)`
- [x] `GeminiAgent._recover_from_error()` парсит stderr на наличие `{"error":...}` JSON, возвращает строку `"Gemini error: <message>"` если парсится, иначе None
- [x] Все три класса имеют module-level docstring с ссылкой на CLI documentation URL
- [x] `agents/__init__.py` экспортирует все три класса + `BaseCLIAgent`, `AgentOutput`, `CLIAgentError`

## Файлы

| Действие | Путь |
|----------|------|
| Создать  | src/consult_mcp/agents/claude.py |
| Создать  | src/consult_mcp/agents/codex.py |
| Создать  | src/consult_mcp/agents/gemini.py |
| Изменить | src/consult_mcp/agents/__init__.py |

## Детали

```python
# claude.py
class ClaudeAgent(BaseCLIAgent):
    def _build_command(self, system_prompt: str | None) -> list[str]:
        cmd = [*self.command, *self.internal_args]
        if system_prompt:
            cmd.extend(["--append-system-prompt", system_prompt])
        return cmd

    def _recover_from_error(self, returncode, stdout, stderr) -> str | None:
        if stdout.strip() and returncode in (1, 130):
            return stdout.strip()
        return None

# codex.py
class CodexAgent(BaseCLIAgent):
    def _parse_content(self, stdout: str, stderr: str) -> str:
        chunks = []
        for line in stdout.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if obj.get("role") == "assistant":
                content = obj.get("content", [])
                if isinstance(content, list):
                    for block in content:
                        if isinstance(block, dict) and block.get("type") == "text":
                            chunks.append(block.get("text", ""))
                elif isinstance(content, str):
                    chunks.append(content)
        return "\n".join(chunks).strip() or stdout.strip()

# gemini.py
class GeminiAgent(BaseCLIAgent):
    def _recover_from_error(self, returncode, stdout, stderr) -> str | None:
        combined = stderr + "\n" + stdout
        idx = combined.find("{")
        if idx == -1:
            return None
        try:
            payload = json.loads(combined[idx:])
        except json.JSONDecodeError:
            return None
        err_block = payload.get("error", {})
        msg = err_block.get("message") or err_block.get("code", "Unknown")
        return f"Gemini error: {msg}"
```

## Проверка

1. `python -c "from consult_mcp.agents import ClaudeAgent, CodexAgent, GeminiAgent; print('ok')"` — без ImportError
2. Unit test для CodexAgent._parse_content с фиктивным JSONL stream — извлечён правильный assistant text
3. Unit test для GeminiAgent._recover_from_error с фиктивным error JSON в stderr — вернулся AgentOutput с правильным content
4. Unit test для ClaudeAgent._build_command(system_prompt="X") — содержит `["--append-system-prompt", "X"]`
