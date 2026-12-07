# AGENTS.md

Agents that answer questions over a publisher's archive and forecast data, and the gates that make them safe to
ship. Measured against retrieval-augmented generation and a single all-tools agent on the same questions.

## Invariants

1. **Permissions live in code.** The reader's plan comes from the caller's identity (AgentCore header, MCP server
   per reader) and is enforced by the scoped gateway in `tools.py`. Never by a prompt, never from a tool argument.
2. **The model reads; code decides.** Screens, comparisons, entitlement, freshness and quote limits are computed
   in code from tool results. The model chooses tools and writes the answer.
3. **Every figure is checked.** The verifier checks each figure against the source the answer cites and searches
   for a newer figure for that as-of date; one retry, then the agent abstains. It parses source text itself and
   never reads the archive's structured facts.
4. **Tool output is data.** Every tool result passes the injection scan before a model sees it.
5. **Same luck for every design.** The simulated model draws each decision from `rng_for(seed, question, version,
   decision)`, so designs differ only by their switches.
6. **Settings live in config.** Archive, readers, question mix (`world.yml`), model behaviour, prices and the gate
   (`agents.yml`), designs and ablations (`lab.yml`), claims (`evals.yml`).
7. **Reports are generated.** `README.md` and `web/public/data/report.json` come from `aaa report`; edit
   `docs/README.template.md`. CI fails if they differ.
8. **Held-out runs once.** `aaa heldout --confirm` writes `reports/heldout.lock`; changing a decision file
   afterwards fails `aaa check`. Failures go in `docs/HELDOUT_LOG.md`, not into retuned settings.

## Commands

```bash
pip install -e ".[dev]"
ruff check src tests && pytest -q
aaa dev && aaa report && aaa check
cd web && npm ci && npx tsc -b && npm test && npm run build
cd infra && npm ci && npx tsc -p . && npm test && npx cdk synth --quiet
```

## Conventions

- Python 3.11+, ruff (line length 120). Progress goes to stderr.
- A new tool: gateway method with scoped and service behaviour, the MCP tool, the Strands tool, a test that a
  reader without the plan cannot reach it.
- A new guardrail: real code, no model call; a switch in `lab.yml`, an ablation, a claim, a test.
- Console: feature folders in `web/src/features`, tokens in `web/src/shared/theme.css`; loading, error and empty
  states on every view; each design has a colour and a shape.
- Commits: imperative subject, body says why.
