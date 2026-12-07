"""The archive tools over MCP, for any agent that speaks it (Claude, Strands, an AgentCore Gateway target).
One server per verified reader: the plan comes from the deployment's identity layer (AAA_READER here), never from a
tool argument."""
from __future__ import annotations

import os

from mcp.server.mcpserver import MCPServer

from .config import world
from .guardrails import scan_injection
from .tools import Gateway
from .world import build


def server(reader: str | None = None, as_of: str | None = None) -> MCPServer:
    w = build(world(), "dev", 1)
    gw = Gateway(w, "scoped", reader or os.environ.get("AAA_READER", "anonymous"), as_of or w.W["today"])
    mcp = MCPServer("archive-answer-agents")

    @mcp.tool()
    def search_archive(query: str, k: int = 5) -> list[dict]:
        """Search the articles this reader's plan includes."""
        return [{**h, "text": scan_injection(h["text"])[0]} for h in gw.search_archive(query, as_of=gw.as_of, k=k)]

    @mcp.tool()
    def get_article(article_id: str) -> dict | None:
        """One article, if the reader's plan includes it."""
        a = gw.get_article(article_id)
        return None if a is None else {**a, "text": scan_injection(a["text"])[0]}

    @mcp.tool()
    def get_forecast(country: str, indicator: str, year: int, as_of: str) -> dict | None:
        """EIU's forecast for a country, indicator and year as of a date (enterprise plans)."""
        return gw.get_forecast(country, indicator, year, as_of)

    @mcp.tool()
    def screen_forecasts(region: str, indicator: str, year: int, as_of: str) -> list[dict] | None:
        """EIU's forecasts for every country in a region as of a date (enterprise plans)."""
        return gw.screen_forecasts(region, indicator, year, as_of)

    mcp.gateway = gw
    return mcp
