# 2. Every figure is verified against its source and its date

## Context
Forecasts are revised monthly, so a figure is right only for a date; models pick older figures, misread the year,
or produce one when the archive has none.

## Decision
Answers state each figure in a fixed form with its as-of date and source. The verifier checks the figure appears in
the cited source and looks for a newer one the reader could have had on that date (data API for enterprise clients,
an archive search for everyone else, read with its own parser). On failure the agent retries once, then abstains.

## Consequences
More model calls and latency per answer, and an abstention where a figure cannot be stood behind.
