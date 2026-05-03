"""Claude Code CLI agent — wraps the ``claude`` binary in non-interactive print mode.

Reference: https://docs.claude.com/en/docs/claude-code/cli-reference

Notes:
- IT-001 base config: ``--print --model sonnet`` (no mutation flags).
- ``--append-system-prompt`` is injected dynamically per-call when a persona is selected.
- Mutation flags (``--permission-mode acceptEdits``) live in IT-002 ``mutation_args`` and
  activate only for the ``implement`` tool.
- Claude sometimes exits with code 1 or 130 even when stdout contains a usable answer;
  the recovery hook treats those as soft failures and salvages the content.
"""

from __future__ import annotations

from consult_mcp.agents.base import BaseCLIAgent


class ClaudeAgent(BaseCLIAgent):
    """Claude CLI with system-prompt injection and graceful exit recovery."""

    NATIVE_SYSTEM_PROMPT_SUPPORT = True

    def _build_command(self, system_prompt: str | None) -> list[str]:
        cmd = [*self.command, *self.internal_args]
        if system_prompt:
            cmd.extend(["--append-system-prompt", system_prompt])
        return cmd

    def _recover_from_error(self, returncode: int, stdout: str, stderr: str) -> str | None:
        # Claude often returns code 1 or 130 (SIGINT-like) after producing usable
        # output. If stdout is non-empty, treat as success.
        if stdout.strip() and returncode in (1, 130):
            return stdout.strip()
        return None
