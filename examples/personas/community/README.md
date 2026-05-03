# Community personas

Curated review-style personas you can drop into your `~/.consult-mcp/personas/`
to extend `consult-mcp`. **These files are NOT auto-loaded** — copy a single
`.md` into your home dir to enable it. Updates to this pack do not propagate
automatically; re-copy after upgrading `consult-mcp` to pick up changes.

## What's in the pack

| Persona | Description | Best agent | Canonical prompt |
| --- | --- | --- | --- |
| `security_reviewer` | Auth/crypto/injection/OWASP top-10 reviewer; emits structured JSON findings | claude or codex | `Review this code: <snippet with potential injection / weak crypto / hardcoded secret>` |
| `perf_reviewer` | N+1 queries, hot-path allocations, Big-O, sync calls in hot loops; structured JSON findings | claude or codex | `Review this loop: <code that might fan out DB queries or do nested O(n²)>` |
| `regex_explainer` | Walks a regex token-by-token + flags edge cases; plain prose, no JSON | gemini or claude | `Explain this regex: ^(?=.*[A-Z])(?=.*\d).{8,}$` |

All three were manually tested on `claude` + `gemini` on 2026-05-03 — see the
`tested:` frontmatter field in each file for the exact canonical prompt and
expected behaviour.

## Install

```sh
# One-shot copy:
cp examples/personas/community/security_reviewer.md ~/.consult-mcp/personas/

# Then call from any tool that takes `persona`:
consult({ "agent": "claude", "prompt": "<code>", "persona": "security_reviewer" })
```

Restart your MCP client after the first copy so the registry rescans
`~/.consult-mcp/personas/`. Subsequent copies of new personas also need a
restart — the registry reads the directory once at startup.

## Namespace policy

Community persona names are guaranteed not to collide with built-ins:

```text
default | architect | reviewer | researcher | researcher_current
coder   | skeptic   | planner
```

A user-dir copy with a name matching a built-in **does** override the built-in
(`PersonaRegistry._build` loads built-ins first, then `~/.consult-mcp/personas/`
on top). Community files are validated against the reserved list during CI, so
none of them ship with colliding names.

## Update policy

Each file has a `version:` field in its frontmatter (e.g. `version: "0.7.0"`).
After upgrading `consult-mcp`, compare with the current
`examples/personas/community/<name>.md` to see if your local copy lags. A
`consult-mcp persona doctor` helper to detect drift automatically is on the
backlog — for now, the CHANGELOG entry is the canonical signal that a community
persona changed.

## Contributing

New community personas live as PRs against
[`examples/personas/community/`](.). Before opening a PR:

1. Read [`Docs/persona-file-contract.md`](../../../Docs/persona-file-contract.md)
   for the file format, length limits, and naming policy.
2. Run the validator locally:

   ```sh
   python -m scripts.validate_personas examples/personas/community
   ```

   It enforces: required frontmatter, no HTML comments in body,
   `system_prompt` ≤ 800 chars, file size < 1500 bytes, non-reserved name,
   non-trivial `tested:` field. The same script runs in CI.
3. Manually test the persona on at least two agents (`claude`, `codex`,
   `gemini`) with a canonical prompt, and record the result in the `tested:`
   frontmatter field.
4. Keep the system prompt focused. ≤ 500 chars is preferred; 800 is the hard
   ceiling. If a persona needs more context than that, it probably wants its
   own MCP tool, not just a system prompt.
