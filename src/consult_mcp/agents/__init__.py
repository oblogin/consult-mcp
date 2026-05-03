"""CLI agent wrappers — async subprocess execution with parsing and recovery hooks."""

from consult_mcp.agents.base import AgentOutput, BaseCLIAgent, CLIAgentError
from consult_mcp.agents.claude import ClaudeAgent
from consult_mcp.agents.codex import CodexAgent
from consult_mcp.agents.gemini import GeminiAgent
from consult_mcp.agents.registry import AgentRegistry

__all__ = [
    "AgentOutput",
    "AgentRegistry",
    "BaseCLIAgent",
    "CLIAgentError",
    "ClaudeAgent",
    "CodexAgent",
    "GeminiAgent",
]
