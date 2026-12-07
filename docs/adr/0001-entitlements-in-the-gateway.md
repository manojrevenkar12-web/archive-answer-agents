# 1. Entitlements are enforced by the tool gateway, not the prompt

## Context
Readers are on three plans. The quickest way to build an agent is one service account that can read everything,
with the reader's plan written into the system prompt.

## Decision
Every tool call goes through a gateway that knows the reader's plan from the caller's identity and filters
search, refuses articles and refuses the forecast API in code. In AgentCore the plan arrives in an allow-listed
request header set by the identity layer; over MCP, one server is bound to one reader.

## Consequences
An agent cannot hand a reader data their plan does not include, whatever it is told. The ablation that leaves
entitlements to the prompt measures what that costs.
