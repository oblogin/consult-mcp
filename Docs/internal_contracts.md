# Internal contracts — `*_impl` extractions for `delegate_implementation`

**Audit date:** 2026-05-03 (IT-010/A-00). Frozen against `consult-mcp` v0.8.0.

This document is the contract surface that `delegate_implementation` (IT-010) consumes
when it calls `planner`, `implement`, `diff_review`, and `codereview` internally.
The composite tool **must not** depend on undocumented fields: anything not listed
here is implementation detail and may change.

The tools are decorated with `@_server.mcp.tool()`. The decorator is pure
registration — it does **not** add normalisation, error wrapping, or
serialization. The inner function body **is** the implementation.

For composability we therefore split each tool into:

```python
async def _xxx_impl(...):
    """body — full logic, sole source of truth."""

@_server.mcp.tool()
async def xxx(...):
    """docstring (becomes the MCP tool description)."""
    return await _xxx_impl(...)
```

**Backward compatibility:** every public response shape below is preserved
verbatim by the extraction. Existing tests for these four tools must continue
to pass without modification — that is the regression gate.

---

## `PlannerResult` — `tools/planner.py`

`_planner_impl(agent, problem, depth="tree", timeout_seconds=None) -> dict`

### Success — JSON parsed cleanly

```python
{
    "status": "success",
    "agent": str,             # echoed back
    "plan": {
        "summary": str,       # may be ""
        "tasks": [
            {
                "id": str,                # non-empty after .strip()
                "title": str,             # non-empty
                "depends_on": list[str],  # always [] for depth="flat"
                "estimated_size": "S" | "M" | "L",
            },
            ...
        ],
    },
    "depth": "flat" | "tree",
    "metadata": dict,
}
```

### Success — JSON parse failed (`parse_error`)

```python
{
    "status": "success",
    "agent": str,
    "raw_response": str,       # full agent output, untrimmed
    "parse_error": True,
    "metadata": dict,
}
```

### Error

```python
{"status": "error", "error": {"type": str, "message": str}}
```

`type` ∈ `{server_not_initialized, unknown_agent, invalid_depth, empty_input}`,
or whatever `run_with_persona` propagates for agent-side failures.

### Notes for composition

- `parse_error` is **success-with-raw** — caller decides whether to use
  `raw_response` as plan-text or treat as a failure. `delegate_implementation`
  uses raw if non-empty, errors out otherwise.
- `tasks` is non-empty when `parse_error` is absent.

---

## `ImplementResult` — `tools/implement.py`

`_implement_impl(agent, plan, base_path, constraints="", timeout_seconds=600.0) -> dict`

Activates the agent's `mutation_args` for the duration of this call. The
function enforces `CONSULT_MCP_ALLOWED_BASE` allowlist; `delegate_implementation`
should pass `base_path` through unchanged so the same gate applies.

### Success

```python
{
    "status": "success",
    "agent": str,
    "response": str,                 # agent's narrative summary
    "mode": "git" | "mtime",
    "files_modified": list[str],     # always present
    "files_created": list[str],
    "files_deleted": list[str],
    "metadata": {
        "duration_seconds": float,
        "returncode": int,
    },
    # only when mode == "git":
    "diff": {
        "text": str,
        "stat": str,
        "truncated": bool,
        # optional: "full_path": str (for very large diffs spilled to disk)
    },
}
```

### Error (CLIAgentError) — partial diff included

```python
{
    "status": "error",
    "agent": str,
    "error": {
        "type": str,
        "message": str,
        "returncode": int | None,
        "stderr_excerpt": str,
    },
    "partial_diff": {
        "mode": "git" | "mtime",
        "diff_text": str,            # present in git mode
        "files_modified": list[str], # always — see normalisation below
        ...                          # other capture fields best-effort
    } | {"mode": ..., "error": str},
    "metadata": {
        "duration_seconds": float,
        "mode": "git" | "mtime",
    },
}
```

### Error (validation, before agent run)

```python
{"status": "error", "error": {"type": str, "message": str}}
```

`type` ∈ `{server_not_initialized, unknown_agent, empty_input,
base_path_not_found, base_path_not_dir, base_path_forbidden,
base_path_unconfigured}`.

### Notes for composition

- `files_modified` / `files_created` / `files_deleted` are present in success.
  In error paths the `partial_diff` is best-effort — fields may be missing.
- `delegate_implementation` normalises both shapes via `extract_review_payload`
  (see below).

---

## `DiffReviewResult` — `tools/diff_review.py`

`_diff_review_impl(agents, diff_text=None, git_ref=None, cwd=None, focus="", timeout_seconds=None) -> dict`

### Success / Partial

```python
{
    "status": "success" | "partial" | "error",   # via overall_status(results)
    "reviews": [
        {
            "status": "success" | "error",
            "agent": str,
            "persona": str,
            "response": str | None,
            "metadata": {...},
            # error path:
            "error": {"type": str, "message": str, ...},
        }, ...
    ],
    "summary_metrics": {
        "total": int, "succeeded": int, "failed": int,
        "wall_time_seconds": float, "max_duration_seconds": float,
    },
}
```

### Error (validation)

```python
{"status": "error", "error": {"type": str, "message": str}}
```

`type` ∈ `{server_not_initialized, empty_input, missing_input,
mutually_exclusive, missing_cwd, git_error}`.

### Notes for composition

- If diff is empty → returns `status="success"` with empty `reviews` and
  summary `"No changes"`.
- `delegate_implementation` calls this when `payload.diff_text` is non-empty.

---

## `CodeReviewResult` — `tools/codereview.py`

`_codereview_impl(agents, files, focus="", timeout_seconds=None) -> dict`

### Success / Partial

```python
{
    "status": "success" | "partial" | "error",
    "reviews": [
        {
            "status": "success" | "error",
            "agent": str,
            "persona": str,
            "response": str | None,
            "findings": {            # parsed by parse_findings()
                "summary": str,
                "findings": [
                    {"severity": "...", "description": "...",
                     "title"?: str, "location"?: str}, ...
                ],
            } | None,                # None if unparseable + no fallback hits
            "metadata": {...,
                "findings_parse_error"?: True,    # only when parse failed
            },
        }, ...
    ],
    "summary": {                     # parallel_summary metrics
        "total": int, "succeeded": int, "failed": int,
        "wall_time_seconds": float, "max_duration_seconds": float,
    },
}
```

### Error (validation / file)

```python
{"status": "error", "error": {"type": str, "message"|"path": str}}
```

`type` ∈ `{server_not_initialized, empty_input, file_not_found,
file_too_large, file_total_too_large, unsupported_path}` (the last few come
from `load_files_into_prompt` via ValueError(name)).

### Notes for composition

- `delegate_implementation` calls this **only** as a fallback when
  `payload.diff_text` is empty but `payload.modified_files` is non-empty
  (typical for `mtime`-mode `implement` results in non-git workspaces).

---

## `extract_review_payload(impl_result) -> ReviewPayload`

A single helper isolates the review-stage branching from the schema of
`implement`. Returns:

```python
@dataclass(frozen=True)
class ReviewPayload:
    diff_text: str | None         # populated iff git diff is available
    modified_files: list[str]     # always — empty if no changes detected
    base_path: str | None         # echoed for codereview cwd context
```

Resolution rules:

| `impl_result["status"]` | `mode` | Source for `diff_text` | Source for `modified_files` |
| --- | --- | --- | --- |
| `success` | `git` | `impl_result["diff"]["text"]` | `files_modified ∪ files_created` |
| `success` | `mtime` | `None` (not available) | `files_modified ∪ files_created` |
| `error` | `git` | `partial_diff["diff_text"]` (if present) | `partial_diff.get("files_modified", [])` |
| `error` | `mtime` | `None` | `partial_diff.get("files_modified", [])` |

Empty payload → `delegate_implementation` returns `reviews.status="skipped"`
with `reason="no_changes_detected"`.

---

## Status taxonomy for `delegate_implementation`

`compute_status(plan_result, impl_result, review_results) -> str`:

| Plan | Implement | Reviews | `status` | `stage_failed` |
| --- | --- | --- | --- | --- |
| ok | ok | all ok | `success` | `None` |
| ok | ok | ≥1 fail or skipped | `partial_success` | `None` |
| ok | error | best-effort or skipped | `partial_error` | `"implement"` |
| error | not run | not run | `error` | `"plan"` |

The composite tool **never raises**. Programming errors in any sub-call are
caught and surfaced as `status="error"` / `"partial_error"` with a structured
`error` dict.

---

## Regression guard

Before merging the extraction PR:

```sh
pytest tests/test_tool_planner.py \
       tests/test_tool_implement.py \
       tests/test_tool_diff_review.py \
       tests/test_tool_codereview.py \
       -v
```

Must remain green with **zero changes** to those tests. That is the contract
this document protects.
