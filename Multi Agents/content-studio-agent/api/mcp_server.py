"""MCP tools for Content Studio. Each tool is a thin call into content_studio.service.

Rules are enforced by the core, not here: approve still fails while a
high-severity flag is unacknowledged, whoever calls it.
"""

from __future__ import annotations

import sys
from pathlib import Path

from mcp.server.mcpserver import MCPServer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from content_studio import service  # noqa: E402
from content_studio.orchestrator import article_text  # noqa: E402

mcp = MCPServer(
    name="content-studio",
    instructions=(
        "Content Studio writes Bangalore city news with three agents: researcher, writer, editor. "
        "Assign a story, then read the article and its risk flags. A human editor decides: approve, rework or kill. "
        "Approval needs every high-severity flag acknowledged first; never acknowledge a flag the human has not reviewed."
    ),
)


def _brief(run: dict) -> dict:
    return {
        "id": run["id"], "state": run["state"], "topic": run["topic"], "domain": run["domain"],
        "article": article_text(run.get("edited"), with_flags=False) if run.get("edited") else "",
        "flags": [{"index": i, **f, "acknowledged": i in run["acks"]} for i, f in enumerate((run.get("edited") or {}).get("flags", []))],
        "can_approve": run["can_approve"], "approve_blocker": run["approve_blocker"],
        "rework_count": run["rework_count"], "cost_usd": run["cost_usd"], "error": run["error"],
    }


@mcp.tool()
def assign_story(topic: str, angle: str = "", domain: str = "civic", source_urls: list[str] | None = None) -> dict:
    """Assign a Bangalore story. Runs researcher, writer and editor, and returns the article and its risk flags.
    domain is one of civic, transport, weather, crime, events. Takes up to a minute."""
    return _brief(service.assign_story(topic, angle, domain, source_urls or []))


@mcp.tool()
def list_stories(state: str = "") -> list[dict]:
    """List recent stories. Filter by state, e.g. awaiting_approval."""
    return service.list_runs(state or None)


@mcp.tool()
def get_story(run_id: str) -> dict:
    """Get one story: the article, its flags and whether it can be approved."""
    return _brief(service.get_run(run_id))


@mcp.tool()
def acknowledge_flag(run_id: str, index: int) -> dict:
    """Mark a flag as reviewed by the human editor. Only call this when the human says they have checked it."""
    return _brief(service.acknowledge_flag(run_id, index, True))


@mcp.tool()
def approve_story(run_id: str, note: str = "") -> dict:
    """Approve a story for publishing. Fails while any high-severity flag is unacknowledged."""
    return _brief(service.approve(run_id, note))


@mcp.tool()
def rework_story(run_id: str, agent: str, note: str) -> dict:
    """Send a story back to the researcher, writer or editor with a note on what to change. At most 3 reworks."""
    return _brief(service.rework(run_id, agent, note))


@mcp.tool()
def retry_story(run_id: str) -> dict:
    """Run a failed story again from the step where it stopped. Does not count as a rework."""
    return _brief(service.retry(run_id))


@mcp.tool()
def kill_story(run_id: str, reason: str) -> dict:
    """Kill a story. The reason goes to the agent owner's improvement inbox."""
    return _brief(service.kill(run_id, reason))


@mcp.tool()
def list_failures(status: str = "new") -> list[dict]:
    """The agent owner's inbox: reworks, kills and failed evals waiting for an improvement round."""
    return service.list_failures(status or None)


@mcp.tool()
def overview() -> dict:
    """Last 7 days: stories, go rate, cost per article, open failures and adopted harness changes."""
    return service.overview()
