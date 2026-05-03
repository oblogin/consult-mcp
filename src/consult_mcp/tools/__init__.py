"""MCP tool modules — imported for side-effect registration of @mcp.tool() decorators.

Adding a new tool: create a module here, decorate the entry function with
``@mcp.tool()`` from ``consult_mcp.server``, and add an import below.
"""

# Tools are registered as side effects of these imports.
from consult_mcp.tools import (  # noqa: F401
    apilookup,
    challenge,
    codereview,
    consensus,
    consult,
    consult_parallel,
    council,
    debate_cancel,
    debate_export,
    debate_list,
    debate_replay,
    debate_run,
    debate_start,
    debate_status,
    delegate_implementation,
    diff_review,
    implement,
    planner,
)
