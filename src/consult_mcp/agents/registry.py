"""Agent registry — discovers and instantiates CLI agents from JSON configs.

Sources scanned at load time, in priority order (later wins):
1. Built-in: ``importlib.resources.files("consult_mcp") / "conf" / "*.json"``
2. User overrides: ``~/.consult-mcp/agents/*.json``

A user file with the same ``name`` as a built-in replaces the built-in entirely.

Each config must contain: ``name``, ``command``, ``internal_args``, ``timeout_seconds``,
``agent_class``. The ``agent_class`` field is a fully-qualified import path
(e.g. ``"consult_mcp.agents.claude.ClaudeAgent"``) resolved via importlib.

Malformed JSON or unknown agent_class is logged at WARNING and the file is skipped —
one bad config does not prevent the registry from loading.
"""

from __future__ import annotations

import importlib
import importlib.resources
import json
import logging
from pathlib import Path

from consult_mcp.agents.base import BaseCLIAgent

log = logging.getLogger("consult_mcp.agents.registry")

REQUIRED_FIELDS = ("name", "command", "internal_args", "timeout_seconds", "agent_class")

# User configs may only resolve agent_class to modules under this prefix. Built-in configs
# go through the same path but always reference consult_mcp.agents.* so this is a no-op
# for them. The point is to deny user JSON the ability to import arbitrary third-party
# modules (which would execute their top-level code).
_AGENT_CLASS_PREFIX = "consult_mcp.agents."


def _user_agents_dir() -> Path:
    return Path.home() / ".consult-mcp" / "agents"


def _builtin_configs() -> list[tuple[str, dict]]:
    """Read all built-in JSON configs. Returns list of (source_label, config_dict)."""
    out: list[tuple[str, dict]] = []
    conf_dir = importlib.resources.files("consult_mcp") / "conf"
    try:
        entries = list(conf_dir.iterdir())
    except (OSError, FileNotFoundError) as exc:
        # Corrupt/incomplete install — log and continue with no built-ins rather than
        # crashing the entire registry. User configs may still load.
        log.warning("Cannot list built-in conf directory: %s", exc)
        return out
    for entry in entries:
        if not entry.name.endswith(".json"):
            continue
        try:
            data = json.loads(entry.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            log.warning("Skipping malformed built-in config %s: %s", entry.name, exc)
            continue
        out.append((f"builtin:{entry.name}", data))
    return out


def _user_configs() -> list[tuple[str, dict]]:
    """Read user override configs from ~/.consult-mcp/agents/*.json."""
    out: list[tuple[str, dict]] = []
    user_dir = _user_agents_dir()
    if not user_dir.is_dir():
        return out
    for entry in sorted(user_dir.iterdir()):
        if not entry.is_file() or entry.suffix != ".json":
            continue
        try:
            data = json.loads(entry.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            log.warning("Skipping malformed user config %s: %s", entry, exc)
            continue
        out.append((f"user:{entry.name}", data))
    return out


def _validate(label: str, cfg: dict) -> bool:
    """Check required fields. Returns True if valid; logs warning + returns False otherwise."""
    for field in REQUIRED_FIELDS:
        if field not in cfg:
            log.warning("Skipping %s: missing required field %r", label, field)
            return False
    if not isinstance(cfg["command"], list) or not cfg["command"]:
        log.warning("Skipping %s: 'command' must be a non-empty list", label)
        return False
    if not isinstance(cfg["internal_args"], list):
        log.warning("Skipping %s: 'internal_args' must be a list", label)
        return False
    return True


def _resolve_class(agent_class: str) -> type[BaseCLIAgent]:
    """Import ``agent_class`` and return the class object.

    Only modules under ``consult_mcp.agents.`` are allowed — this prevents a user
    config (or anyone who can write to ``~/.consult-mcp/agents/*.json``) from
    triggering arbitrary code execution via ``importlib.import_module``.

    Raises ValueError if the path is malformed, outside the allowlist, or the symbol
    is not a BaseCLIAgent subclass.
    """
    if not isinstance(agent_class, str):
        raise ValueError(f"agent_class must be a string, got {type(agent_class).__name__}")
    if "." not in agent_class:
        raise ValueError(f"agent_class must be a dotted path, got {agent_class!r}")
    module_path, _, class_name = agent_class.rpartition(".")
    if not module_path.startswith(_AGENT_CLASS_PREFIX):
        raise ValueError(
            f"agent_class {agent_class!r} is outside the allowed namespace "
            f"({_AGENT_CLASS_PREFIX}*)"
        )
    try:
        module = importlib.import_module(module_path)
    except ImportError as exc:
        raise ValueError(f"cannot import module {module_path!r}: {exc}") from exc
    try:
        cls = getattr(module, class_name)
    except AttributeError as exc:
        raise ValueError(f"module {module_path!r} has no attribute {class_name!r}") from exc
    if not isinstance(cls, type) or not issubclass(cls, BaseCLIAgent):
        raise ValueError(f"{agent_class!r} is not a BaseCLIAgent subclass")
    return cls


def _instantiate(label: str, cfg: dict) -> BaseCLIAgent | None:
    """Build a BaseCLIAgent instance from a validated config dict."""
    # Validate every primitive field BEFORE resolving the class — _resolve_class
    # triggers importlib.import_module which executes the target module's top-level
    # code. Allowlist restricts that to consult_mcp.agents.*, but we still avoid
    # the side-effect for any malformed config.
    mutation_args_raw = cfg.get("mutation_args", [])
    if not isinstance(mutation_args_raw, list):
        log.warning("Skipping %s: 'mutation_args' must be a list", label)
        return None
    if not isinstance(cfg.get("name"), str) or not cfg["name"].strip():
        log.warning("Skipping %s: 'name' must be a non-empty string", label)
        return None
    try:
        timeout_seconds = float(cfg["timeout_seconds"])
    except (TypeError, ValueError):
        log.warning(
            "Skipping %s: 'timeout_seconds' must be a number, got %r",
            label, cfg.get("timeout_seconds"),
        )
        return None
    try:
        cls = _resolve_class(cfg["agent_class"])
    except ValueError as exc:
        log.warning("Skipping %s: %s", label, exc)
        return None
    try:
        return cls(
            name=cfg["name"],
            command=list(cfg["command"]),
            internal_args=list(cfg["internal_args"]),
            mutation_args=list(mutation_args_raw),
            timeout_seconds=timeout_seconds,
        )
    except (TypeError, ValueError) as exc:
        log.warning("Skipping %s: failed to instantiate %s: %s", label, cfg["agent_class"], exc)
        return None


class AgentRegistry:
    """Singleton registry of available CLI agents.

    Use ``AgentRegistry.load()`` to scan disk and build the registry. Subsequent calls
    use the existing instance unless ``reload()`` is called explicitly.
    """

    _instance: AgentRegistry | None = None

    def __init__(self, agents: dict[str, BaseCLIAgent]) -> None:
        self._agents = agents

    @classmethod
    def load(cls, *, force: bool = False) -> AgentRegistry:
        """Return the singleton registry. ``force=True`` re-scans disk."""
        if cls._instance is None or force:
            cls._instance = cls._build()
        return cls._instance

    @classmethod
    def _build(cls) -> AgentRegistry:
        agents: dict[str, BaseCLIAgent] = {}
        # Built-ins first, user overrides last so they win on name collision.
        for label, cfg in _builtin_configs() + _user_configs():
            if not _validate(label, cfg):
                continue
            agent = _instantiate(label, cfg)
            if agent is None:
                continue
            if agent.name in agents:
                log.info("Override %r from %s replaces previous registration", agent.name, label)
            agents[agent.name] = agent
        log.info("AgentRegistry loaded %d agents: %s", len(agents), sorted(agents))
        return cls(agents)

    def reload(self) -> None:
        """Re-scan disk and replace the in-memory map atomically."""
        rebuilt = type(self)._build()
        self._agents = rebuilt._agents

    def get(self, name: str) -> BaseCLIAgent:
        """Look up an agent by name. Raises KeyError if unknown."""
        try:
            return self._agents[name]
        except KeyError:
            raise KeyError(
                f"No agent registered as {name!r}. Available: {sorted(self._agents)}"
            ) from None

    def names(self) -> list[str]:
        """Return all registered agent names, sorted."""
        return sorted(self._agents)
