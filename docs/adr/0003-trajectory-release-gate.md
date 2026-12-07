# 3. Model versions ship through a gate that reads trajectories

## Context
A newer, cheaper model can answer about as well on an evaluation set while calling tools carelessly: skipping the
data API, dropping the as-of date, trying data the reader does not have. Final answers can hide that until the
day the archive changes.

## Decision
Every candidate runs through the platform on the team's evaluation questions. A version may ship if it answers at
most one point worse than production and keeps production's share of clean trajectories; the cheapest right answer
wins.

## Consequences
Cheaper models can ship when they are disciplined, and are held back when they are not; the gate table in the
README shows the decision and its cost.
