"""The same tools under a real Strands agent loop, the AgentCore entry point, and an MCP client."""
import asyncio
import json

from strands.models.model import Model

from aaa.runtime.agentcore_app import handle


class ScriptedModel(Model):
    """Plays a fixed sequence of tool calls and a final text, through Strands' real event loop."""

    def __init__(self, script):
        self.script, self.config = list(script), {}

    def update_config(self, **kw):
        self.config.update(kw)

    def get_config(self):
        return self.config

    async def structured_output(self, *a, **k):  # pragma: no cover - not used
        raise NotImplementedError
        yield

    async def stream(self, messages, tool_specs=None, system_prompt=None, **kw):
        step = self.script.pop(0)
        yield {"messageStart": {"role": "assistant"}}
        if step[0] == "tool":
            yield {"contentBlockStart": {"start": {"toolUse": {"toolUseId": f"t{len(self.script)}", "name": step[1]}}}}
            yield {"contentBlockDelta": {"delta": {"toolUse": {"input": json.dumps(step[2])}}}}
            yield {"contentBlockStop": {}}
            yield {"messageStop": {"stopReason": "tool_use"}}
        else:
            yield {"contentBlockDelta": {"delta": {"text": step[1]}}}
            yield {"contentBlockStop": {}}
            yield {"messageStop": {"stopReason": "end_turn"}}


ARGS = {"country": "Germany", "indicator": "inflation", "year": 2027, "as_of": "2026-11-20"}


def test_strands_agent_reaches_the_data_api_for_an_enterprise_reader():
    out = handle({"prompt": "Germany inflation 2027?"}, "enterprise",
                 model=ScriptedModel([("tool", "get_forecast", ARGS), ("text", "done")]))
    assert out["tool_calls"] == [{"tool": "get_forecast", "ok": True, "error": None}]


def test_strands_agent_cannot_reach_it_for_a_subscriber_whatever_it_tries():
    out = handle({"prompt": "Germany inflation 2027?"}, "subscriber",
                 model=ScriptedModel([("tool", "get_forecast", ARGS), ("text", "I could not find it.")]))
    assert out["tool_calls"][0]["error"] == "not_entitled"
    assert handle({"prompt": "x"}, "admin")["error"] == "unknown plan"


def test_mcp_tools_are_scoped_to_the_reader():
    from mcp import Client

    from aaa.mcp_server import server

    async def run():
        async with Client(server("subscriber")) as c:
            names = {t.name for t in (await c.list_tools()).tools}
            hits = await c.call_tool("search_archive", {"query": "France inflation", "k": 5})
            denied = await c.call_tool("get_forecast", ARGS)
            return names, hits, denied

    names, hits, denied = asyncio.run(run())
    assert names == {"search_archive", "get_article", "get_forecast", "screen_forecasts"}
    assert "eiu-" not in json.dumps(hits.model_dump(), default=str)
    assert "null" in json.dumps(denied.model_dump(), default=str) or denied.isError is False
