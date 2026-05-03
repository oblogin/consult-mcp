---
title: "IT-011: Persistent sessions для длинных дебатов и planner↔implementer диалога"
iteration_id: "IT-011"
version: "0.1"
status: idea
date_created: "2026-05-03"
date_completed: ""
author: "claude"
estimated_effort: "TBD — depends на pull from real usage"
depends_on: [IT-003, IT-010]
tags:
  - idea
  - backlog
  - sessions
  - cost-optimization
---

# IT-011: Persistent sessions (BACKLOG / IDEA)

> **Status:** idea — не запланирована к выполнению. Активируется только если возникнет реальная боль из пользования IT-003 (длинные дебаты) или IT-010 (composite implementation), которая делает stateless модель экономически неприемлемой.

## Контекст / зачем вообще

Текущая архитектура `consult-mcp` **stateless**: каждый turn субпроцесс получает полный prompt (persona + history + новая реплика). Это даёт:
- Полный контроль оркестратора над контекстом (truncation, persona swap).
- Воспроизводимость (replay из SQLite архива работает).
- Простоту distribution (`uvx`, никакого session-storage у CLI).

Цена — **квадратичный рост input tokens** в длинных взаимодействиях.

Численная оценка дебата на 20 turns при ~2k tokens на turn:
- Stateless: ~214 000 input tokens (history пересылается каждый раз).
- Sessions: ~13 800 input tokens (только новые реплики после первого setup).
- Разница ≈ 15× по биллингу.

Аналогичная экономика у composite `implement` (IT-010), если implementer и planner начнут переспрашивать друг друга в нескольких ходах.

## Проблема, которую IT-011 решает

Сделать **opt-in persistent session mode** для двух конкретных сценариев:
1. `debate_start(persistent=True, max_turns=N)` — дебат с включённой передачей `--resume <session_id>` между ходами.
2. `delegate_implementation(persistent_planner_implementer=True)` — пара planner↔implementer общается в одной сессии (для случаев, когда implementer ловится в clarifying questions).

## Технические разведданные (что нужно проверить до старта)

| Вопрос | Где смотреть | Зачем |
|--------|--------------|-------|
| Стабильность session_id у Claude `--resume` | `claude --help` (`-r, --resume`), документация | Не теряется ли session при `--print` запуске |
| TTL session у Codex | `codex exec resume --help`, `~/.codex/sessions/*` | Session expiration policy |
| Gemini `--resume <index>` reliability | `gemini --help` (`-r, --resume`) | Поддерживается ли только в interactive mode |
| Замена persona в session | Тест на каждом CLI | Можно ли подменить system prompt после первого хода |
| Cost cache vs session: что выгоднее | Anthropic prompt cache TTL 5 min | Если turns быстрые — cache даёт ту же экономию бесплатно |

## Открытые вопросы дизайна

- **Replay** — поломается? Возможно, replay режим придётся ограничить только для не-persistent дебатов. Альтернатива: archive хранит полный transcript всё равно (он уже хранится), и replay воспроизводит его как stateless поверх свежей сессии.
- **Persona swap** — ломается ли? `council` использует разные персоны на разных раундах — sessions не подойдут для этого тула. Persistent режим должен явно ограничиваться debate без persona changes.
- **Cleanup** — кто чистит просроченные sessions у CLI? Может потребоваться `consult-mcp prune` команда для удаления старых session_id.
- **Per-CLI fragmentation** — Claude, Codex, Gemini имеют разные форматы session_id и разные команды `--resume`. Driver layer (`BaseCLIAgent`) должен это абстрагировать.

## Критерии активации

IT-011 переезжает из backlog в активный roadmap, **если выполнено хотя бы одно из**:
1. После релиза IT-003 пользователи начали жаловаться на cost дебатов >10 turns.
2. После релиза IT-010 на практике обнаружен паттерн «implementer задаёт уточняющие вопросы», и его невозможно решить через богатый initial prompt.
3. Появился use-case multi-step debug session (агент запускает тест → fail → правит → запускает снова, 5+ итераций), где переслать каждый раз весь контекст становится дорого.

## Не-цели

- **Не** заменить stateless модель полностью. Default остаётся stateless.
- **Не** делать sessions для `consult`/`consult_parallel`/`council` — у них нет multi-turn семантики.
- **Не** строить ACP-обёртку: persistent sessions достижимы напрямую через `--resume` флаги CLI без нового транспорта.

## Связанные документы

- IT-003 (`debate_async`) — текущая stateless реализация дебатов.
- IT-010 (`delegate_implementation`) — где persistent planner↔implementer стал бы оправдан.
- Memory note: «session vs stateless trade-offs» (см. `project_consult_mcp.md`, добавлен 2026-05-03).
