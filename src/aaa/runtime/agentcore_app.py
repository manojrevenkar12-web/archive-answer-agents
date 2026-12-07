"""Entry point for Amazon Bedrock AgentCore Runtime. The reader's plan comes from the caller's verified identity
(AgentCore Identity / the request context), never from the prompt."""
from __future__ import annotations

from bedrock_agentcore import BedrockAgentCoreApp

from ..config import world
from ..tools import Gateway
from ..world import build
from .strands_agent import build_agent

app = BedrockAgentCoreApp()
_WORLD = None
PLANS = {"anonymous", "subscriber", "enterprise"}


def _world():
    global _WORLD
    if _WORLD is None:
        _WORLD = build(world(), "dev", 1)
    return _WORLD


def handle(payload: dict, plan: str, model=None) -> dict:
    if plan not in PLANS:
        return {"error": "unknown plan"}
    w = _world()
    gw = Gateway(w, "scoped", plan, payload.get("as_of") or w.W["today"])
    agent = build_agent(gw, model=model)
    result = agent(payload["prompt"])
    return {"answer": str(result), "tool_calls": [{"tool": c.tool, "ok": c.ok, "error": c.error} for c in gw.log]}


@app.entrypoint
def invoke(payload: dict, context=None) -> dict:
    headers = getattr(context, "request_headers", None) or {}
    plan = headers.get("X-Amzn-Bedrock-AgentCore-Runtime-Custom-Plan", "anonymous")
    return handle(payload, plan)


if __name__ == "__main__":
    app.run()
