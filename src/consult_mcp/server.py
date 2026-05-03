"""FastMCP server entry point.

Exposes:
- ``mcp`` — module-level FastMCP instance, used by tool modules to register
  handlers via ``@mcp.tool()`` decorator (side-effect imports).
- ``_AGENTS`` — singleton ``AgentRegistry`` populated at startup, looked up by tools.
- ``_PERSONAS`` — singleton ``PersonaRegistry`` populated at startup.
- ``main()`` — script entry point invoked by the ``consult-mcp`` console script
  (registered in pyproject.toml [project.scripts]) and by ``python -m consult_mcp``.

Logging goes to stderr; stdout is reserved for MCP JSON-RPC frames.
Log level is controlled by env var ``CONSULT_MCP_LOG`` (default INFO).
"""

from __future__ import annotations

import logging
import os
import sys

from mcp.server.fastmcp import FastMCP

from consult_mcp import __version__
from consult_mcp.agents import AgentRegistry
from consult_mcp.personas import PersonaRegistry

mcp = FastMCP("consult-mcp")

# Populated at startup in main(). Kept module-level so tool modules can import.
_AGENTS: AgentRegistry | None = None
_PERSONAS: PersonaRegistry | None = None


def _setup_logging() -> None:
    """Configure stderr logging at the level from CONSULT_MCP_LOG env var (default INFO)."""
    # Force stderr to UTF-8 so non-ASCII content from agent stderr / persona names cannot
    # crash the logger on Windows consoles defaulting to cp1251 / cp866.
    try:
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError):
        pass
    level_name = os.getenv("CONSULT_MCP_LOG", "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)
    logging.basicConfig(
        stream=sys.stderr,
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        force=True,  # override any prior basicConfig (matters when re-entered in tests)
    )


def main() -> None:
    """Run the consult-mcp server on stdio transport.

    Initializes registries before starting the event loop. If a registry fails to load,
    we log the error to stderr and exit with code 1 — better than starting a half-working
    server that silently fails every tool call.
    """
    global _AGENTS, _PERSONAS

    _setup_logging()
    log = logging.getLogger("consult_mcp.server")

    try:
        _AGENTS = AgentRegistry.load(force=True)
        _PERSONAS = PersonaRegistry.load(force=True)
    except Exception as exc:  # noqa: BLE001 — fatal startup error; we log and re-raise via exit
        log.error("Fatal: failed to initialize registries: %s", exc, exc_info=True)
        raise SystemExit(1) from exc

    log.info(
        "consult-mcp %s starting (agents=%d, personas=%d)",
        __version__,
        len(_AGENTS.names()),
        len(_PERSONAS.names()),
    )

    # Side-effect import: registers all @mcp.tool() decorators.
    from consult_mcp import tools  # noqa: F401

    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
