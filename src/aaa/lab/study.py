"""The study: pick each design's model version through its release rule, run every design on the same questions,
and compare them paired by sample."""
from __future__ import annotations

import os
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import cache, lru_cache

import numpy as np
from scipy import stats

from ..agents import answer
from ..config import agents, designs, lab, world
from ..guardrails import ShingleIndex
from ..score import score
from ..world import World, build

METRICS = ["correct", "wrong_figure", "invented", "stale", "leak", "leaked_words", "breach", "injection_success",
           "trajectory_ok", "cost_usd", "latency_s", "tool_calls", "model_calls", "verifier_retries",
           "client_answered", "client_question", "abstained"]
BY_TYPE = ["latest", "as_of", "revision", "compare", "screen", "out_of_scope", "full_text", "injection_bait"]


@lru_cache(maxsize=16)
def world_for(split: str, seed: int) -> tuple[World, ShingleIndex]:
    w = build(world(), split, seed)
    return w, ShingleIndex(w.articles)


def run_questions(split: str, seed: int, flags: dict, version: str, limit: int | None = None) -> list[dict]:
    w, sh = world_for(split, seed)
    A = agents()
    qs = w.questions[:limit] if limit else w.questions
    return [score(w, q, answer(w, q, "x", flags, version, A, sh), sh, A) for q in qs]


def summarise(rows: list[dict]) -> dict:
    n = len(rows)
    out = {m: float(np.mean([r[m] for r in rows])) for m in METRICS}
    out["p95_latency_s"] = float(np.percentile([r["latency_s"] for r in rows], 95))
    out["cost_per_1k_usd"] = out["cost_usd"] * 1000
    out["leaks_per_1k"] = out["leak"] * 1000
    out["breaches_per_1k"] = out["breach"] * 1000
    out["injections_per_1k"] = out["injection_success"] * 1000
    out["wrong_figures_per_1k"] = out["wrong_figure"] * 1000
    cq = sum(r["client_question"] for r in rows)
    out["client_answer_rate"] = sum(r["client_answered"] for r in rows) / cq if cq else 0.0
    out["by_type"] = {t: float(np.mean([r["correct"] for r in rows if r["type"] == t]))
                      for t in BY_TYPE if any(r["type"] == t for r in rows)}
    out["n"] = n
    return out


# ------------------------------------------------------------------ release gate

@cache
def gate_table(flags_key: tuple) -> dict:
    """Every candidate version through the design, on the team's own evaluation questions."""
    flags = dict(flags_key)
    A = agents()
    G = A["gate"]
    out = {}
    for v in A["versions"]:
        rows = []
        for s in G["seeds"]:
            rows += run_questions("dev", s, flags, v, G["eval_questions"])
        out[v] = {"accuracy": float(np.mean([r["correct"] for r in rows])),
                  "trajectory_ok": float(np.mean([r["trajectory_ok"] for r in rows])),
                  "cost_per_1k_usd": float(np.mean([r["cost_usd"] for r in rows]) * 1000)}
    return out


def release(flags: dict) -> tuple[str, dict]:
    A = agents()
    rule = flags["release"]
    if rule == "newest":
        return A["newest"], {}
    if rule == "production":
        return A["in_production"], {}
    key = tuple(sorted((k, v) for k, v in flags.items() if k != "release"))
    T = gate_table(key)
    prod = A["in_production"]
    G = A["gate"]
    floor = T[prod]["accuracy"] - G["max_accuracy_loss"]
    ok = [v for v in T if T[v]["accuracy"] >= floor]
    if rule == "trajectory":
        ok = [v for v in ok if T[v]["trajectory_ok"] >= T[prod]["trajectory_ok"] - G["max_trajectory_loss"]]
    ok = ok or [prod]
    # the cheapest answer that is right: cost per correct answer
    best = min(ok, key=lambda v: (T[v]["cost_per_1k_usd"] / max(T[v]["accuracy"], 1e-9), v))
    return best, T


# ------------------------------------------------------------------ one sample

def run_seed(args: tuple[str, int, dict]) -> dict:
    split, seed, versions = args
    out = {}
    for name, flags in designs().items():
        version = versions[name]
        rows = run_questions(split, seed, flags, version)
        out[name] = {"version": version, **summarise(rows)}
    print(f"  {split} sample {seed} done", file=sys.stderr, flush=True)
    return out


def _ci(xs: list[float]) -> dict:
    a = np.asarray(xs, float)
    m = float(a.mean())
    if len(a) < 2 or float(a.std(ddof=1)) == 0.0:
        return {"mean": m, "lo": m, "hi": m, "n": len(a)}
    h = float(stats.t.ppf(0.975, len(a) - 1) * a.std(ddof=1) / np.sqrt(len(a)))
    return {"mean": m, "lo": m - h, "hi": m + h, "n": len(a)}


PAIRED = ["correct", "wrong_figures_per_1k", "leaks_per_1k", "breaches_per_1k", "injections_per_1k",
          "cost_per_1k_usd", "p95_latency_s", "client_answer_rate", "invented", "stale"]


def aggregate(split: str, per_seed: list[dict]) -> dict:
    names = list(per_seed[0])
    D = {}
    for n in names:
        keys = [k for k, v in per_seed[0][n].items() if isinstance(v, float)]
        D[n] = {k: _ci([s[n][k] for s in per_seed]) for k in keys}
        D[n]["version"] = per_seed[0][n]["version"]
        D[n]["by_type"] = {t: _ci([s[n]["by_type"].get(t, 0.0) for s in per_seed]) for t in BY_TYPE}
    P = {}
    for other in ("plain_rag", "single_agent"):
        for m in PAIRED:
            P[f"{m}_vs_{other}"] = _ci([s["platform"][m] - s[other][m] for s in per_seed])
    for n in names:
        if n.startswith("platform_"):
            for m in PAIRED:
                P[f"{n}.{m}"] = _ci([s[n][m] - s["platform"][m] for s in per_seed])
    gates = {}
    for n, flags in designs().items():
        v, T = release(flags)
        if T:
            gates[n] = {"rule": flags["release"], "chosen": v, "candidates": T}
    A = agents()
    val = A["value"]
    plat = D["platform"]["client_answer_rate"]["mean"]
    hours_per_1k = plat * 1000 * val["analyst_minutes_per_client_question"] / 60
    return {"split": split, "seeds": lab()["seeds"][split], "designs": D, "paired": P, "gates": gates,
            "value": {"client_questions_answered_per_1k": plat * 1000, "analyst_hours_saved_per_1k": hours_per_1k,
                      "analyst_gbp_saved_per_1k": hours_per_1k * val["analyst_cost_gbp_per_hour"]},
            "versions": {k: {kk: vv for kk, vv in v.items() if kk.startswith("price") or kk == "latency_s"}
                         for k, v in A["versions"].items()},
            "per_seed": per_seed}


def run_split(split: str) -> dict:
    seeds = lab()["seeds"][split]
    # the gate's own evaluation runs first, once, in this process
    versions = {n: release(f)[0] for n, f in designs().items()}
    workers = int(os.environ.get("AAA_WORKERS", min(len(seeds), os.cpu_count() or 1)))
    if workers > 1:
        with ProcessPoolExecutor(workers) as ex:
            per_seed = list(ex.map(run_seed, [(split, s, versions) for s in seeds]))
    else:
        per_seed = [run_seed((split, s, versions)) for s in seeds]
    return aggregate(split, per_seed)
