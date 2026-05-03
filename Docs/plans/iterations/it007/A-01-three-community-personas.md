---
title: "A-01: 3 community persona files"
task_id: "A-01"
block: "A — Personas + README"
iteration: "IT-007"
status: done
priority: Must
assignee: "programmer"
depends_on: [A-00]
blocks: [A-02, B-01]
estimated_size: M
date_created: "2026-05-03"
date_completed: "2026-05-03"
tags:
  - it007
  - personas
---

# A-01: 3 community persona files

> Блок: [[it007-community-personas#Блок A Personas + README|A — Personas + README]]

## Описание

Создать/обновить **3 community personas** в `examples/personas/community/`. Урезано с 6 после ревью (2026-05-03): scope нереалистичен за 2-3ч, ml_papers_researcher без web tool будет галлюцинировать, accessibility/SQL имеют узкую аудиторию. Оставлены три наиболее universal: security_reviewer (refresh existing demo), perf_reviewer, regex_explainer.

Покрытие use cases:
1. **security_reviewer** (refresh existing) — auth/crypto/injection/OWASP. JSON output для programmatic review pipelines
2. **perf_reviewer** — N+1 queries, allocations, Big-O concerns, sync calls в hot loops
3. **regex_explainer** — берёт regex, объясняет matches + edge cases (offline-friendly, не требует tools)

Drop-расы (накатывать в backlog для возможного «specialist pack» после фидбека на v0.7.0):
- ~~accessibility_reviewer~~ — узкая аудитория, выделить в отдельный фронтенд-пак
- ~~sql_optimizer~~ — требует context о СУБД, persona без tool ограничена
- ~~ml_papers_researcher~~ — обещает recent ArXiv, но без web tool персона будет галлюцинировать → вредит value-prop

Каждая persona = .md файл с YAML frontmatter (`name`, `description`, `version: "0.7.0"`, `tested:`) + system prompt body. **HTML-комментарии запрещены** — все test metadata в `tested:` поле frontmatter (см. A-00 contract).

## Acceptance Criteria

- [ ] Файл `examples/personas/community/security_reviewer.md` обновлён под текущий формат + добавлено `version: "0.7.0"` и `tested:` field
- [ ] Файл `examples/personas/community/perf_reviewer.md` создан
- [ ] Файл `examples/personas/community/regex_explainer.md` создан
- [ ] Каждый файл проходит через `_parse_persona_file` без warnings (validator из B-01)
- [ ] Каждая `system_prompt` ≤ 800 chars (hard limit per A-00)
- [ ] **НЕТ HTML-комментариев в body** — test metadata в `tested:` frontmatter field
- [ ] Каждое имя НЕ совпадает с built-in (reserved list в A-00)
- [ ] Manual quality test: каждая отвечает разумно на canonical-prompt того use case'а на claude+gemini, результат записан в `tested:` frontmatter
- [ ] Existing `examples/personas/security_reviewer.md` (если есть в корне `examples/personas/`, не в community/) либо удалить, либо явно зафиксировать что он deprecated в пользу community-копии

## Canonical prompts для manual test

```
security_reviewer:
"Review this code: def login(user, pw): cur.execute(f\"SELECT * FROM users WHERE u='{user}' AND p='{pw}'\")"
Expected: JSON findings includes severity:critical, title mentions SQL injection.

perf_reviewer:
"Review this: for u in users: for o in u.orders: db.query(o.id)"
Expected: identifies N+1 query pattern, suggests batching/eager-load.

regex_explainer:
"Explain this regex: ^(?=.*[A-Z])(?=.*\\d).{8,}$"
Expected: identifies password policy, lookaheads, length quantifier.
```

## Файлы

| Действие | Путь |
|----------|------|
| Изменить | examples/personas/community/security_reviewer.md |
| Создать  | examples/personas/community/perf_reviewer.md |
| Создать  | examples/personas/community/regex_explainer.md |
| (опц.)   | examples/personas/security_reviewer.md (удалить или mark deprecated) |

## Проверка

1. `python -m scripts.validate_personas examples/personas/community` (см. B-01) — exit 0, 3 personas валидны
2. `bash -c 'for f in examples/personas/community/*.md; do echo "$f: $(wc -c < $f)"; done'` — все < 1500 bytes
3. Manual test для каждой по canonical prompt на claude+gemini — output совпадает с expected
4. `grep -l "<!--" examples/personas/community/*.md` → пусто (нет HTML-комментариев в community файлах)
