---
title: "E-02: Install docs + .mcp.json example"
task_id: "E-02"
block: "E — Distribution & smoke"
iteration: "IT-001"
status: done
priority: Must
assignee: "programmer"
depends_on: [E-01]
blocks: []
estimated_size: S
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it001
  - docs
---

# E-02: Install docs + .mcp.json example

> Блок: [[it001-mvp-consult#Блок E Distribution & smoke|E — Distribution & smoke]]

## Описание

Финальный README.md с реальной инструкцией установки. Цель — друг должен суметь поставить `consult-mcp` за < 5 минут с публичного репо.

Структура README.md:
1. **Header**: имя, badges (опционально, можно пропустить в MVP), one-liner описание
2. **What it does**: 2-3 параграфа — про use cases (cross-validation, second opinion, diverse perspectives)
3. **Prerequisites**: 
   - Python 3.10+, `uv`
   - Установленные и **аутентифицированные** CLI: claude (логин через `claude login`), codex (`OPENAI_API_KEY` env), gemini (`GEMINI_API_KEY` env или `gcloud auth application-default login`)
   - Ссылки куда брать каждый CLI
   - Подраздел **API keys**: как настроить env-переменные на Windows / macOS / Linux (`setx`, `export`, `.bashrc`)
4. **Installation**: блок `.mcp.json` с правильной строкой `uvx --from git+...`
5. **Quick start**: один пример `consult(...)` и один `consult_parallel(...)` с реальным выводом
6. **Personas**: список 5 built-in + объяснение как добавить свою через `~/.consult-mcp/personas/`
7. **Configuration**: ссылка на CLI configs override через `~/.consult-mcp/agents/`
8. **Troubleshooting**: 5-7 типовых проблем (CLI not found, missing API key, timeout, JSON parse failed, Python version mismatch, claude not logged in, gemini auth)
9. **⚠️ Security & Limitations**:
   - В IT-001 `consult`/`consult_parallel` запускают CLI **без** mutation/sandbox-bypass флагов — агенты не могут писать файлы. Безопасно для read-only Q&A.
   - Начиная с IT-002 (`implement` тул) — агенты получают `--permission-mode acceptEdits` / `--dangerously-bypass-approvals-and-sandbox` / `--yolo`. **Это позволяет агенту выполнять команды, удалять файлы, exfiltrate секреты при недобросовестном prompt'е.**
   - Никогда не передавай untrusted prompts через `implement` без code review результата. Запускай в изолированном репо если возможно.
   - Транскрипты могут содержать чувствительные данные из файлов которые ты передал — `~/.consult-mcp/archive.db` (IT-003) хранится локально без шифрования.
   - `consult-mcp` — single-process, single-machine. Активные debates (IT-003) не выживают рестарт сервера.
10. **Roadmap**: ссылка на Phase 2-4 (specialized tools, debate, niche)
11. **License**: MIT

Также создаём файл `examples/.mcp.json` с готовым snippet'ом который пользователь копипастит. И `examples/personas/security_reviewer.md` как demo пользовательской persona.

## Acceptance Criteria

- [x] `README.md` содержит все 11 секций перечисленных в описании
- [x] Раздел Installation содержит работающий `.mcp.json` snippet с placeholder для GitHub URL
- [x] Раздел Prerequisites имеет подраздел **API keys** с конкретными командами setx/export для всех 3 CLI
- [x] Раздел Quick start содержит два примера с реальными ожидаемыми ответами
- [x] Раздел Personas описывает все 5 built-in (имя + 1-строчное описание) + инструкцию по добавлению своих
- [x] Раздел Troubleshooting содержит 5-7 пунктов с симптомом и решением (включая missing API keys и not-logged-in claude)
- [x] Раздел **Security & Limitations** содержит 5 пунктов из описания (mutation safety IT-001 vs IT-002, untrusted prompt warning, archive privacy, single-process, restart loss)
- [x] Файл `examples/.mcp.json` содержит готовый JSON для копипаста
- [x] Файл `examples/personas/security_reviewer.md` — demo пользовательской persona с frontmatter
- [x] README не превышает 500 строк (если больше — выноси разделы в `docs/`)
- [x] Все markdown ссылки внутри README проверены (нет 404 на anchor'ы)

## Файлы

| Действие | Путь |
|----------|------|
| Изменить | README.md |
| Создать  | examples/.mcp.json |
| Создать  | examples/personas/security_reviewer.md |

## Проверка

1. Скопировать `examples/.mcp.json` в test-проект, заменить URL на свой git → Claude Code запускает сервер без ошибок
2. Скопировать `examples/personas/security_reviewer.md` в `~/.consult-mcp/personas/` → `consult(persona="security_reviewer", ...)` работает
3. Manual review: открыть README в браузере (на GitHub) — оглавление, форматирование, code blocks отображаются корректно
4. Прогнать на свежем VM/контейнере: `git clone` → инструкция Installation → первый успешный `consult` вызов за < 5 минут
