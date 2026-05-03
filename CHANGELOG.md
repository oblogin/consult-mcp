# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.10.1] — 2026-05-03

Cross-review patch release — 9 correctness fixes surfaced by running
`codereview` (claude+codex+gemini) on the IT-006/007/008/010 code that
shipped earlier today. No API changes; existing behaviour is preserved
where correct, fixed where buggy.

### Fixed

- **Personas finally reach Codex and Gemini.** Until this release, only
  Claude consumed the `system_prompt` parameter (via
  `--append-system-prompt`); Codex and Gemini silently ignored it because
  their CLIs have no system-prompt flag in non-interactive mode. Tools
  built on personas (`consult`, `codereview`, `consensus`, `challenge`,
  `council`, `debate_*`, `planner`, `diff_review`, `apilookup`) were
  effectively running with default behaviour on those agents. Fix:
  `BaseCLIAgent.NATIVE_SYSTEM_PROMPT_SUPPORT` flag (default `False`); when
  false, `run()` prepends the persona text to the user prompt with a
  `## System instructions` header. Claude overrides the flag to `True`
  and continues to use the CLI flag.
- **`debate_run` no longer orphans the loop task on disconnect.**
  Previously the `asyncio.CancelledError` path swallowed the cancellation
  and returned a result the closed channel could not deliver; the inner
  loop kept running. Fix: cancel the inner task explicitly and re-raise so
  FastMCP can propagate the signal. Also `CancellationRegistry.release()`
  in a `finally` so registry entries don't leak across many runs.
- **`delegate_implementation` now actually never raises.** The docstring
  promised a structured failure for any sub-tool exception, but the four
  `_*_impl` calls were unguarded. Each stage is now wrapped in
  `try / except Exception` returning the documented `error` /
  `partial_error` / `partial_success` shapes.
- **`delegate_implementation` codereview fallback no longer reports
  spurious file-not-found.** `implement` returns `files_modified` as
  paths relative to `base_path`, but `codereview` reads them relative to
  its own cwd. The fallback now resolves each entry against `base_path`
  before passing it on.
- **`delegate_implementation` filters explicit `reviewer_agents` against
  the implementer.** The default-resolver excluded the implementer; an
  explicit list did not. Now both branches enforce no-self-review,
  logging a warning when an entry was dropped.
- **`delegate_implementation` default-resolver respects the registry.**
  When the configured default reviewer pool included an agent that was
  not loaded (e.g. CLI not in PATH), the resolver returned it anyway and
  the review later failed. Now intersected with `_AGENTS.names()`.
- **`debate_export` enumerates legacy turns.** Archived turns missing the
  `index` field all defaulted to 0, so every legacy debate exported as
  "Turn 1, Turn 1, Turn 1...". Now uses the positional counter as a
  fallback. Also reconciles the `succeeded` / `error` fields: a non-empty
  `error` now forces `status="error"` regardless of `succeeded`.
- **`debate_export` size guard uses exact UTF-8 byte counts.** The earlier
  approximation summed per-turn body lengths plus a 4 KiB constant,
  ignoring `error_message`, `topic`, JSON escaping, and multi-byte
  characters — payloads above 5 MiB could slip past. Now uses
  `json.dumps(...).encode("utf-8")` for the JSON path.
- **`debate_export` failed-turn callouts handle CRLF.** Windows-origin
  error messages with `\r\n` previously left a raw CR in the markdown
  blockquote, which some renderers treat as a line break. Now both
  `\r\n` and lone `\r` are normalised before escaping `\n`. Topic also
  strips a leading BOM before rendering as the heading.
- **`council` uses the IT-008 unified return contract.** Stage failures
  used `status="error"` / `"partial"`; now `failed` / `success` with a
  `partial: True` marker for degraded results, matching `debate_run`.
  Top-level `try / except` added so unhandled exceptions in
  `run_parallel` / `run_with_persona` produce a structured `failed`
  envelope instead of escaping the tool.
- **`scripts/validate_personas.py` hardening.** File size now read via
  `path.stat().st_size` (the previous `len(text.encode("utf-8"))` after
  `read_text` undercounted on Windows because CRLF was normalised to LF).
  Reserved-name comparison now case-insensitive. Missing frontmatter
  surfaces an explicit error instead of silently skipping the
  `tested:` / HTML-comment checks. `UnicodeDecodeError` is caught
  alongside `OSError`. The `>=` boundary is `>` so a file at exactly
  the documented limit passes.

### Added

- `tests/test_base_agent.py::test_system_prompt_falls_back_to_prepend_when_not_natively_supported`
  exercises the new `NATIVE_SYSTEM_PROMPT_SUPPORT` fallback.

## [0.10.0] — 2026-05-03

> Skipped 0.9 to reserve it for IT-009 (Web UI), which is still in draft.

### Added

- **`delegate_implementation` MCP tool** — single-call composite that
  orchestrates **plan → implement → review** by chaining the existing
  `planner`, `implement`, and `diff_review` / `codereview` tools. The plan
  emitted by the planner is rendered to a deterministic markdown via
  `render_plan_to_markdown` (no LLM in the middle of the handoff). The review
  stage auto-routes to `diff_review` when a git diff is available, otherwise
  falls back to `codereview` against the list of modified files (mtime-mode
  workspaces). Default `reviewer_agents` excludes the implementer so an agent
  doesn't review its own diff. Returns one of `success` /
  `partial_success` / `partial_error` / `error` with `stage_failed` for the
  failing stage. **Never raises** — all errors surface as structured fields.
- **`render_plan_to_markdown(plan)`** — pure deterministic renderer
  (`tools/_plan_renderer.py`). Accepts both bare and wrapped planner output;
  invalid task entries are skipped with a warning, never raised.
- **`extract_review_payload(impl_result, base_path)`** — single normaliser
  (`tools/_review_payload.py`) that isolates `delegate_implementation` from
  `implement`'s schema variation across success/error and git/mtime modes.
- **`Docs/internal_contracts.md`** — frozen audit of the four sub-tool
  contracts (`PlannerResult`, `ImplementResult`, `DiffReviewResult`,
  `CodeReviewResult`) and the `delegate_implementation` status taxonomy.
  Single source of truth for downstream composition.
- **`_planner_impl` / `_implement_impl` / `_diff_review_impl` /
  `_codereview_impl`** — explicit internal aliases on the existing tools
  (zero-behaviour-change rename) so composite consumers have a stable
  import-time contract distinct from the MCP-exposed names.
- 26 new unit tests across `test_plan_renderer.py`, `test_review_payload.py`,
  and `test_tool_delegate_implementation.py` (matrix of stage × outcome,
  default-resolver, parse_error guard, codereview fallback, mtime mode,
  validation paths). End-to-end `test_smoke_delegate_implementation.py`
  marked `slow` + `smoke` (skipped without all three CLIs; not a PR gate).

### Changed

- README: tool count 17 → 18, new entry under "File-mutating" tools, and a
  pointer for `delegate_implementation` workflow.
- Roadmap: IT-010 marked shipped.

### Skipped

- 0.9 reserved for IT-009 (Web UI dashboard) — still draft.

## [0.8.0] — 2026-05-03

### Added

- **`debate_run` MCP tool** — synchronous sibling of `debate_start` that
  awaits the loop and emits per-turn progress notifications via the FastMCP
  `Context`. Clients that honour `progressToken` (e.g. Claude Code) see live
  "Turn N/M — agent finished" updates; clients that don't, get a silent no-op
  and the same final result. Non-resumable: client disconnect cancels the
  debate. Use `debate_start` + poll for long-running scenarios.
- **`council` progress + cancellation hooks** — `council` now accepts an
  optional FastMCP `ctx` and emits 3 progress events (one per stage). Also
  takes an optional `council_id`; external `debate_cancel(council_id)`
  honoured between stages (running subprocesses are never killed mid-stage).
  `council_id` is auto-generated when not passed and surfaced in the
  response. Backwards-compatible: callers without `ctx` / `council_id` see
  identical pre-0.8 behaviour.
- **Unified streaming-tool return contract** — `debate_run` returns one of
  `success` / `cancelled` / `failed` shapes; `partial: true` and
  `terminated_by` are included on cancelled or failed paths. Never raises
  out of the tool. `council` follows the same taxonomy with
  `cancelled` + `stage_failed` for between-stage cancellation.
- **`run_debate_loop` `progress_callback` parameter** — optional async
  callback `(turns_done, max_turns, message)`. Loop catches and logs
  callback exceptions so a misbehaving bridge cannot crash the debate.
  Default `None` keeps `debate_start` behaviour identical to v0.7.
- **`tools/_streaming.py` — `ProgressBridge`** — safe wrapper around
  FastMCP `Context.report_progress`: silent no-op when client didn't pass
  `progressToken`, disables itself after the first failed emit (e.g.
  client disconnected), and matches the loop's `ProgressCallback` shape so
  it can be plugged in directly.
- **`Docs/fastmcp-streaming-contract.md`** — empirically-verified
  description of the FastMCP streaming behaviour the implementation relies
  on (no progressToken → silent no-op; disconnect → BrokenResourceError;
  no client-driven timer reset on progress emit).
- 14 unit tests in `tests/test_streaming.py` covering bridge behaviour,
  loop callback wiring, debate_run return shapes (success / cancelled /
  failed / validation), council progress + cancellation between stages.

### Changed

- README: tool count 16 → 17; new "Synchronous streaming debate" subsection.
- Roadmap: IT-008 marked shipped.

## [0.7.0] — 2026-05-03

### Added

- **Community personas pack** — three ready-to-copy personas in
  `examples/personas/community/`: `security_reviewer` (auth/crypto/OWASP, JSON
  findings), `perf_reviewer` (N+1, allocations, Big-O, JSON findings), and
  `regex_explainer` (token-by-token walkthrough, prose). Each carries a
  `tested:` frontmatter field with the canonical prompt and observed agents.
- **Persona file contract** — `Docs/persona-file-contract.md` is now the
  single source of truth for persona format, length limits (≤ 800 chars
  community, ≤ 500 preferred), naming policy (reserved built-in names),
  parser-error matrix, and update policy. The body of a persona file is the
  system prompt verbatim, so HTML comments are now explicitly disallowed in
  community files (`tested:` frontmatter field replaces them).
- **`scripts/validate_personas.py`** — CI gate for community persona files.
  Asserts: parses cleanly, name not in reserved list, `system_prompt` ≤ 800
  chars, no HTML comments in body, non-trivial `tested:` field, file size
  < 1500 bytes. Fails CI on any violation.
- **`tests/test_community_personas.py`** — 11 tests including an invariant
  that the validator's reserved-name list matches the actual built-in
  personas on disk.

### Changed

- README: new "Community pack" subsection under Personas; pointer to
  `Docs/persona-file-contract.md`. Roadmap row added for IT-007.
- The old single-file demo at `examples/personas/security_reviewer.md` was
  deleted; the refreshed version lives in `examples/personas/community/`.

## [0.6.0] — 2026-05-03

### Added

- **`debate_export` tool** — render an active or archived debate as portable
  markdown (default) or stable JSON. Markdown is YAML-frontmatter + sectioned
  transcript, copy-pasteable into Obsidian/Notion. Frontmatter is generated via
  `yaml.safe_dump` so user-controlled fields (`topic`, `agent_name`,
  `error_message`) cannot break it through `:`, `\n` or `---`.
- **Stable `ExportPayload` JSON schema (v1)** — versioned via
  `schema_version: 1`. Programmatic consumers may pin to a version. The shape is
  *not* a copy of `debate_status` — live-poll fields (`next_agent`,
  `pending_turn`) are intentionally excluded; archive fields are normalised so
  legacy debates with missing `duration_seconds` round-trip cleanly.
- **`DebateExportState`** (`debate/export_state.py`) — internal normalisation
  layer between live `DebateState` / archived rows and the public export shape.
- **Size guard** — total response capped at 5 MiB. `truncate_body_chars: int`
  parameter shortens per-turn bodies. Above the cap the tool returns
  `payload_too_large` with the suggested workaround.
- **Running-state export** — running, cancelled, error, pending and completed
  debates can all be exported. Running snapshots are explicitly marked with a
  `> ⚠️ Debate is still running…` callout under the frontmatter, and
  `finished_at` / `terminated_by` are emitted as `null`.
- 15 unit tests including injection vectors (YAML-in-topic, markdown-in-body),
  legacy archive shapes, truncation, payload limits.

### Changed

- README: tools count 15 → 16, new “Export format” subsection in async-debate docs.
- Roadmap: IT-006 marked shipped.

### Skipped

- IT-005 (PyPI publish) — explicitly dropped on 2026-05-03; distribution remains
  `uvx --from git+...` only.

## [0.4.0] — 2026-05-03

### Added

- **`planner` tool** — structured task decomposition. Wraps the new `planner` persona
  which emits strict JSON `{summary, tasks: [{id, title, depends_on, estimated_size}]}`.
  Tool parses + validates; on parse failure returns `parse_error: true` with the raw
  response so the caller can fall back. ``depth="flat"`` strips `depends_on` to `[]`.
- **`diff_review` tool** — git-diff regression review. Accepts either ``diff_text``
  (raw) or ``git_ref`` + ``cwd`` (loaded via `git diff <ref>`); mutually exclusive.
  Reuses the `reviewer` persona; output shape mirrors `codereview`.
- **`apilookup` tool** — current-docs lookup wrapper. Default agent is `gemini`
  (web search built in via the headless CLI). New `researcher_current` persona
  instructs the agent to cite sources with dates and flag stale info.
- **`planner` persona** — JSON-task-tree output instructions.
- **`researcher_current` persona** — current-year docs focus, web search if available.
- `utils/git_loader.py` — async `load_diff_from_git(ref, cwd, max_size)` helper.
  Standalone (independent of `DiffCapture` from v0.2).

### Changed

- README adds `Niche tools` section with examples of `planner`, `diff_review`,
  `apilookup`. Persona table grows from 6 → 8.

## [0.3.0] — 2026-05-03

### Added

- **Async debate** — five new MCP tools forming a stateful round-robin pipeline:
  - `debate_start(agents, topic, max_turns?, history_window?, terminator?, ...)` —
    kicks off a background loop and returns `debate_id` immediately.
  - `debate_status(debate_id)` — polls current state + transcript; falls back to
    SQLite archive for finished debates.
  - `debate_cancel(debate_id)` — soft cancel via per-id generation counter; loop
    sees it between turns.
  - `debate_list(active_only?, limit?)` — lists active + archived debates.
  - `debate_replay(debate_id)` — full transcript from memory or archive.
- **`council` tool** — atomic 3-stage analysis (independent → cross-rank
  anonymized → synthesis) for quick deliberation in one call.
- **In-memory store** (`DebateStore`) and **per-id cancellation registry**
  (`CancellationRegistry`) under `consult_mcp.debate.state`. Stale-debate sweeper
  marks debates older than 1 hour as `terminated_by="stale"`.
- **Boolean tree terminator** (`parse_terminator`) with presets (`any`,
  `max_turns_only`, `done_only`) and JSON dict syntax (`{"and": [...]}`,
  `{"or": [...]}`, `{"not": ...}`). Recursive depth limit 16.
- **DONE word-boundary detector** — regex with lookbehind/lookahead, scans last
  200 chars, case-insensitive. `"abandoned"`/`"doneness"` do NOT match.
- **SQLite archive** at `~/.consult-mcp/archive.db` — one row per finished debate,
  transcript stored as JSON. Sync-wrapped via `asyncio.to_thread`. Idempotent
  `INSERT OR REPLACE` on `debate_id` primary key.
- **Resource limit** `MAX_ACTIVE_DEBATES=5` (env override
  `CONSULT_MCP_MAX_ACTIVE_DEBATES`) prevents fork-bomb from chained tool calls.

### Changed

- `BaseCLIAgent.run()` now also accepts `cwd` (already shipped in v0.2 for
  `implement`); reused by debate loop to avoid leaking the server's cwd into
  every CLI invocation.
- README adds `Async debate` section with terminator semantics, `Council`
  pattern explanation, and `When to use vs council` decision table.

## [0.2.0] — 2026-05-03

### Added

- **`codereview` tool** — multi-agent code review with structured findings parsing.
  Reads files, sends to N agents in parallel with the `reviewer` persona, parses
  severity-tagged JSON findings (with regex fallback for unstructured responses).
- **`consensus` tool** — multi-agent verdict with optional stance steering
  (`for`/`against`/`neutral`) and optional synthesizer step.
- **`challenge` tool** — anti-sycophancy single-agent pushback. Persona is hardcoded
  to `skeptic`.
- **`implement` tool** ⚠️ — mutation-capable delegation. Activates CLI permission/sandbox
  bypass flags (`--permission-mode acceptEdits`, `--dangerously-bypass-approvals-and-sandbox`,
  `--yolo`) and runs the agent in `cwd=base_path`. Returns a unified diff (git mode) or
  list of changed files (mtime mode) depending on whether `base_path` is a git repo.
- **`skeptic` persona** — instructs the agent to push back, find weaknesses, and reject
  reflexive agreement. Used by `challenge`.
- `tools/_common.py` shared helpers: `load_files_into_prompt`, `run_with_persona`,
  `run_parallel`, `run_parallel_with_prompts`, `parallel_summary`, `overall_status`.
  All tools now use these to avoid duplicated dispatch/error logic.
- `utils/diff_capture.py` — `DiffCapture` class with two modes: git (full unified diff)
  and mtime (file-list only). Used by `implement`.

### Changed

- `BaseCLIAgent` accepts new `mutation_args` field in JSON config and new `cwd` /
  `allow_mutations` keyword args on `run()`. Backward compatible: existing IT-001
  callers (`consult`, `consult_parallel`) do not pass these and behavior is unchanged.
- Built-in CLI configs (`conf/*.json`) gained `mutation_args`:
  - `claude.json`: `["--permission-mode", "acceptEdits"]`
  - `codex.json`: `["--dangerously-bypass-approvals-and-sandbox"]`
  - `gemini.json`: `["--yolo"]`
  These flags activate **only** when `implement` is called. `consult` and friends
  remain read-only.
- `consult` tool refactored to call `run_with_persona` (single source of truth).
  External contract unchanged.

## [0.1.0] — 2026-05-03

### Added

- Initial MVP release.
- `consult` — single-agent invocation with optional persona.
- `consult_parallel` — fan-out to N agents in parallel.
- 5 built-in personas: `default`, `architect`, `reviewer`, `researcher`, `coder`.
- 3 built-in CLI agents: `claude`, `codex`, `gemini`.
- User overrides via `~/.consult-mcp/agents/*.json` and `~/.consult-mcp/personas/*.md`.
- FastMCP server with stdio transport, packaged for `uvx` distribution.
- Smoke tests against real CLI binaries (`pytest -m smoke`).
- GitHub Actions CI: ruff lint + pytest matrix on Python 3.10/3.11/3.12.
