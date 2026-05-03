"""Base async CLI agent — wraps a subprocess invocation with timeout, parsing, and recovery hooks.

The pattern is deliberately narrow: spawn a CLI command, pipe a prompt to its stdin,
collect stdout/stderr until completion or timeout, return parsed content.

Subclasses (claude.py, codex.py, gemini.py) override:
- ``_build_command`` — to inject CLI-specific flags like ``--append-system-prompt``
- ``_parse_content`` — to extract a textual answer from structured output (e.g. JSONL)
- ``_recover_from_error`` — to convert non-zero exit codes into salvageable content
"""

from __future__ import annotations

import asyncio
import logging
import os
import shutil
import signal
import subprocess
import sys
import time
from dataclasses import dataclass, field

_DRAIN_TIMEOUT_SECONDS = 2.0
_GROUP_GRACE_SECONDS = 0.5  # how long to wait between group SIGTERM and hard-kill
_IS_WINDOWS = sys.platform == "win32"

# Spawn each CLI in its own process group / session so that cleanup can take down
# every helper the CLI itself spawned (sandbox runners, language servers, network
# clients). Without this, a timeout/cancel only signals the immediate child and the
# grandchildren keep file handles, ports, and temp dirs alive — a real leak under
# load. POSIX uses start_new_session; Windows uses CREATE_NEW_PROCESS_GROUP +
# CTRL_BREAK_EVENT.
_SPAWN_GROUP_KWARGS: dict = (
    {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}  # type: ignore[attr-defined]
    if _IS_WINDOWS
    else {"start_new_session": True}
)


def _signal_group(proc: asyncio.subprocess.Process, sig: int) -> None:
    """Best-effort: send ``sig`` to every process in the group spawned with ``proc``.

    POSIX: ``killpg(sig)``. Windows: ``CTRL_BREAK_EVENT`` to the group leader,
    which Win32 broadcasts to all console-attached processes in the group. Other
    signals on Windows are not portable; pass ``signal.CTRL_BREAK_EVENT``.

    Captures pgid before signaling so a later getpgid call after the leader exits
    can't fail.
    """
    pid = proc.pid
    if pid is None:
        return
    try:
        if _IS_WINDOWS:
            os.kill(pid, signal.CTRL_BREAK_EVENT)  # type: ignore[attr-defined]
        else:
            os.killpg(os.getpgid(pid), sig)
    except ProcessLookupError:
        return
    except (PermissionError, OSError) as exc:
        # No console (pythonw.exe, Windows service) → CTRL_BREAK_EVENT is a no-op.
        # Log so the silent cleanup-failure is diagnosable.
        logging.getLogger("consult_mcp.agents.base").debug(
            "process-group signal failed (pid=%s sig=%s): %s", pid, sig, exc,
        )


async def _kill_and_drain(proc: asyncio.subprocess.Process) -> None:
    """Best-effort: terminate the subprocess + its whole group, then drain pipes.

    Critical: ``wait()`` (or equivalent) MUST be called even if the process is
    already gone, otherwise asyncio leaves the transport pipes open.

    Sequence:
      1. Send SIGTERM/CTRL_BREAK_EVENT to the whole group.
      2. Wait briefly for cooperative shutdown (helpers + leader).
      3. If still alive: SIGKILL the whole group (POSIX) or hard-kill the leader
         (Windows — taskkill /T would be needed for tree, kept out of scope here).
      4. Close stdin if open and await proc.wait() under a bounded timeout. We do
         NOT call proc.communicate() here because the original communicate() task
         from run() may still own pipe readers; calling it twice on the same
         Process is undocumented and can race the original feed-stdin task.
    """
    if proc.returncode is None:
        # 1. Graceful group-wide signal.
        _signal_group(
            proc,
            signal.CTRL_BREAK_EVENT if _IS_WINDOWS else signal.SIGTERM,  # type: ignore[attr-defined]
        )
        # 2. Brief grace window so helpers get to handle the signal.
        try:
            await asyncio.wait_for(
                asyncio.shield(proc.wait()), timeout=_GROUP_GRACE_SECONDS
            )
        except (asyncio.TimeoutError, asyncio.CancelledError):
            pass
        except Exception:  # noqa: BLE001 — drain best-effort
            pass
        # 3. Still alive → escalate.
        if proc.returncode is None:
            if not _IS_WINDOWS:
                _signal_group(proc, signal.SIGKILL)
            try:
                proc.kill()
            except ProcessLookupError:
                pass
            except Exception:  # noqa: BLE001 — kill is best-effort
                pass
    # 4. Close stdin if not already closed (the cancelled communicate may have
    # left the feed-stdin task pending) and bounded-wait for the leader to be
    # reaped so transports close.
    try:
        if proc.stdin is not None and not proc.stdin.is_closing():
            proc.stdin.close()
    except Exception:  # noqa: BLE001 — best-effort
        pass
    try:
        await asyncio.wait_for(
            asyncio.shield(proc.wait()), timeout=_DRAIN_TIMEOUT_SECONDS
        )
    except asyncio.TimeoutError:
        # Pipes will be closed eventually by GC. We've done what we can without
        # blocking the cancellation/timeout path indefinitely.
        pass
    except (Exception, asyncio.CancelledError):  # noqa: BLE001 — drain best-effort
        # Narrowed: SystemExit and KeyboardInterrupt still propagate. Inside an
        # already-cancelled task, we still want to release after best-effort drain.
        pass


@dataclass
class AgentOutput:
    """Result of a successful CLI agent invocation."""

    content: str
    returncode: int
    stdout: str
    stderr: str
    duration_seconds: float
    sanitized_command: list[str] = field(default_factory=list)


class CLIAgentError(RuntimeError):
    """Raised when a CLI agent invocation fails (non-zero exit, timeout, executable not found).

    ``returncode=None`` indicates the process never produced an exit code (timeout,
    spawn failure, undefined state). ``kind`` disambiguates these so callers don't
    have to guess from the message text.
    """

    KIND_TIMEOUT = "timeout"
    KIND_SPAWN_FAILED = "spawn_failed"
    KIND_NOT_FOUND = "not_found"
    KIND_CLI_ERROR = "cli_error"
    KIND_UNDEFINED = "undefined_state"

    def __init__(
        self,
        message: str,
        *,
        returncode: int | None = None,
        stdout: str = "",
        stderr: str = "",
        kind: str | None = None,
    ) -> None:
        super().__init__(message)
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr
        # Backward-compat for older call sites that still rely on the implicit
        # "returncode=None ⇒ timeout" mapping. Internal call sites in this package
        # all pass kind explicitly; if you're a new caller, prefer that.
        if kind is None:
            kind = self.KIND_TIMEOUT if returncode is None else self.KIND_CLI_ERROR
        self.kind = kind


class BaseCLIAgent:
    """Async wrapper around a CLI subprocess invocation."""

    def __init__(
        self,
        name: str,
        command: list[str],
        internal_args: list[str] | None = None,
        mutation_args: list[str] | None = None,
        timeout_seconds: float = 120.0,
    ) -> None:
        if not command:
            raise ValueError("command must be a non-empty list")
        self.name = name
        self.command = list(command)
        self.internal_args = list(internal_args or [])
        self.mutation_args = list(mutation_args or [])
        self.timeout_seconds = timeout_seconds
        self._log = logging.getLogger(f"consult_mcp.agents.{name}")

    async def run(
        self,
        prompt: str,
        system_prompt: str | None = None,
        timeout: float | None = None,
        cwd: str | None = None,
        allow_mutations: bool = False,
    ) -> AgentOutput:
        """Invoke the CLI and return its parsed output.

        Args:
            prompt: passed via stdin.
            system_prompt: optional persona text; subclasses inject it CLI-specifically.
            timeout: per-call override; default is ``self.timeout_seconds``.
            cwd: working directory for the subprocess. ``None`` = inherit server's cwd.
                 Used by ``implement`` so the agent edits files in a target repo.
            allow_mutations: when True, ``mutation_args`` are appended to the command.
                These contain CLI-specific permission/sandbox bypass flags
                (e.g. ``--permission-mode acceptEdits`` for Claude). DEFAULT IS FALSE
                so ``consult``/``consult_parallel``/``codereview`` are read-only by default.

        Raises ``CLIAgentError`` on timeout, missing executable, or non-zero exit
        that the recovery hook declined to salvage.
        """
        cmd = self._build_command(system_prompt)
        if allow_mutations and self.mutation_args:
            cmd = [*cmd, *self.mutation_args]
        # Fallback: if the subclass doesn't natively support system_prompt as a CLI
        # flag (Codex/Gemini exec modes have no such flag), prepend it to the user
        # prompt so persona instructions still reach the agent. Without this, all
        # persona-based tools silently degrade to "default" behaviour for those CLIs.
        if system_prompt and not self.NATIVE_SYSTEM_PROMPT_SUPPORT:
            prompt = (
                f"## System instructions\n{system_prompt}\n\n"
                f"## User\n{prompt}"
            )
        exe = shutil.which(cmd[0])
        if exe is None:
            raise CLIAgentError(
                f"Executable {cmd[0]!r} not found in PATH for CLI '{self.name}'",
                kind=CLIAgentError.KIND_NOT_FOUND,
            )
        cmd[0] = exe
        sanitized = list(cmd)
        effective_timeout = timeout if timeout is not None else self.timeout_seconds

        self._log.debug(
            "invoking: %s (timeout=%.1fs, cwd=%s, mutations=%s)",
            sanitized, effective_timeout, cwd, allow_mutations,
        )
        start = time.monotonic()

        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=cwd,
                **_SPAWN_GROUP_KWARGS,
            )
        except OSError as exc:
            # TOCTOU: shutil.which passed but spawn failed (perms, OS limits, races).
            raise CLIAgentError(
                f"CLI '{self.name}' failed to spawn: {exc}",
                kind=CLIAgentError.KIND_SPAWN_FAILED,
            ) from exc

        try:
            stdout_bytes, stderr_bytes = await asyncio.wait_for(
                proc.communicate(prompt.encode("utf-8")),
                timeout=effective_timeout,
            )
        except asyncio.TimeoutError as exc:
            await _kill_and_drain(proc)
            raise CLIAgentError(
                f"CLI '{self.name}' timed out after {effective_timeout:.1f}s",
                returncode=None,
                kind=CLIAgentError.KIND_TIMEOUT,
            ) from exc
        except BaseException:
            # Cancellation (CancelledError) and any other unexpected exit must not orphan
            # the subprocess. CancelledError is BaseException, so a bare `except Exception`
            # would let it leak. Re-raise after best-effort cleanup.
            await _kill_and_drain(proc)
            raise

        duration = time.monotonic() - start
        stdout = stdout_bytes.decode("utf-8", errors="replace")
        stderr = stderr_bytes.decode("utf-8", errors="replace")
        if proc.returncode is None:
            # Should not happen — communicate() guarantees a returncode is set.
            raise CLIAgentError(
                f"CLI '{self.name}' returned no exit code (subprocess in undefined state)",
                stdout=stdout, stderr=stderr,
                kind=CLIAgentError.KIND_UNDEFINED,
            )
        rc = proc.returncode

        self._log.debug(
            "completed: rc=%d duration=%.3fs stdout_len=%d stderr_len=%d",
            rc, duration, len(stdout), len(stderr),
        )

        if rc != 0:
            recovered_content = self._recover_from_error(rc, stdout, stderr)
            if recovered_content is not None:
                return AgentOutput(
                    content=recovered_content,
                    returncode=rc,
                    stdout=stdout,
                    stderr=stderr,
                    duration_seconds=duration,
                    sanitized_command=sanitized,
                )
            # Let subclasses inject a structured error message extracted from stdout
            # (e.g. Codex prints {"type":"error", ...} JSONL events instead of stderr).
            # If found, prepend to stderr so callers see something useful in
            # stderr_excerpt instead of an empty string.
            extra_msg = self._extract_error_message(rc, stdout, stderr)
            error_stderr = (
                f"{extra_msg}\n{stderr}" if extra_msg and extra_msg not in stderr else stderr
            )
            raise CLIAgentError(
                f"CLI '{self.name}' exited with status {rc}"
                + (f": {extra_msg}" if extra_msg else ""),
                returncode=rc,
                stdout=stdout,
                stderr=error_stderr,
                kind=CLIAgentError.KIND_CLI_ERROR,
            )

        content = self._parse_content(stdout, stderr)
        return AgentOutput(
            content=content,
            returncode=rc,
            stdout=stdout,
            stderr=stderr,
            duration_seconds=duration,
            sanitized_command=sanitized,
        )

    # ---- subclass extension points ----

    # Override to True iff the subclass injects ``system_prompt`` via a CLI flag in
    # ``_build_command`` (e.g. Claude's ``--append-system-prompt``). Default False
    # makes ``run()`` prepend ``system_prompt`` to the user prompt as a fallback so
    # personas still reach Codex/Gemini, neither of which has a system-prompt flag
    # in non-interactive mode.
    NATIVE_SYSTEM_PROMPT_SUPPORT: bool = False

    def _build_command(self, system_prompt: str | None) -> list[str]:
        """Return the full argv list. Subclasses inject CLI-specific flags here."""
        return [*self.command, *self.internal_args]

    def _parse_content(self, stdout: str, stderr: str) -> str:
        """Extract the textual answer from successful CLI output.

        Default behavior is ``stdout.strip()``. Subclasses (e.g. CodexAgent) override
        to parse JSONL streams or other structured formats.
        """
        return stdout.strip()

    def _recover_from_error(self, returncode: int, stdout: str, stderr: str) -> str | None:
        """Try to salvage **valid assistant content** from a non-zero exit.

        Default returns None — the error propagates as ``CLIAgentError``.
        Subclasses override to recognise CLI-specific graceful failures (e.g. Claude
        emits the answer in stdout but exits 1). DO NOT return error messages here:
        any non-None return is treated as successful output by ``run()``. To surface
        a structured error message instead, use ``_extract_error_message``.
        """
        return None

    def _extract_error_message(self, returncode: int, stdout: str, stderr: str) -> str | None:
        """Pull a CLI-specific error description out of stdout/stderr for a failed run.

        Called by ``run()`` only on the failure path (after ``_recover_from_error``
        returned None). The returned string is appended to ``CLIAgentError.stderr`` so
        callers can show something useful when the CLI prints structured errors to
        stdout (Codex JSONL ``error``/``turn.failed`` events) or non-stderr channels.
        Default returns None.
        """
        return None
