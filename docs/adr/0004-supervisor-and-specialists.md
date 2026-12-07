# 4. A supervisor hands questions to specialists

## Context
One agent with the archive and the data API in one context mixes an article's older figure with the current one.

## Decision
A supervisor routes each question as an A2A-style task: forecast figures to an analyst whose only tools are the data
API, prose to a researcher whose only tool is the archive. Code computes screens and comparisons from their results.

## Consequences
One more model call per question; narrower contexts and narrower permissions per agent.
