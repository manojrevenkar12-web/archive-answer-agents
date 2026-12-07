"""HTTP API: ask one question through a design and get the answer with its full trajectory; and the generated
report for the console. Runs on the development archive (sample 1)."""
from __future__ import annotations

import json
import re
from functools import lru_cache

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from ..agents import answer
from ..config import agents, designs, world
from ..guardrails import ShingleIndex
from ..lab.study import release
from ..paths import ROOT
from ..world import MONTHS, Question, build

app = FastAPI(title="archive-answer-agents", version="0.1.0")


@lru_cache(maxsize=1)
def _world():
    w = build(world(), "dev", 1)
    return w, ShingleIndex(w.articles)


class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    user: str = Field(default="enterprise", pattern="^(anonymous|subscriber|enterprise)$")
    design: str = "platform"


def parse(text: str, user: str) -> Question:
    """Turns a free-text question into one of the archive's question types."""
    w, _ = _world()
    W = w.W
    t = text.strip()
    labels = {k: v["label"] for k, v in W["indicators"].items()}
    ind = next((k for k, lab in labels.items() if lab.lower().replace("the ", "") in t.lower()
                or k.replace("_", " ") in t.lower()), "gdp_growth")
    years = [int(y) for y in re.findall(r"\b(202[67])\b", t)] or [W["years"][0]]
    names = sorted(set(w.countries) | set(W["uncovered"]), key=len, reverse=True)
    found = [c for c in names if c.lower() in t.lower()]
    month = next((i for i, m in enumerate(MONTHS) if m.lower() in t.lower()), None)
    today = W["today"]
    if m := re.search(r"full text of (?:the article )?'([^']+)'", t, re.I):
        a = next((a for a in w.articles.values() if a.title.lower() == m.group(1).lower()), None)
        if a is None:
            raise HTTPException(404, "no article with that title")
        return Question("ask", "full_text", user, today, t, {"article": a.id}, {"kind": "unknown"})
    region = next((r for r in W["regions"] if r.lower() in t.lower()), None)
    if region and (thr := re.search(r"above (-?\d+(?:\.\d+)?)", t)):
        return Question("ask", "screen", "enterprise" if user == "enterprise" else user, today, t,
                        {"region": region, "indicator": ind, "year": years[0], "threshold": float(thr.group(1))},
                        {"kind": "unknown"})
    if not found:
        raise HTTPException(422, "name a country, an indicator (GDP growth, inflation, policy rate) and a year")
    if len(found) >= 2 and "higher" in t.lower():
        keys = [[found[0], ind, years[0]], [found[1], ind, years[0]]]
        return Question("ask", "compare", user, today, t, {"keys": keys}, {"kind": "unknown"})
    key = [found[0], ind, years[0]]
    if month is not None and "since" in t.lower():
        return Question("ask", "revision", user, today, t, {"key": key, "since": f"2026-{month + 1:02d}-15"},
                        {"kind": "unknown"})
    if month is not None:
        return Question("ask", "as_of", user, f"2026-{month + 1:02d}-28", t, {"key": key}, {"kind": "unknown"})
    return Question("ask", "latest", user, today, t, {"key": key}, {"kind": "unknown"})


def ask_question(text: str, user: str, design: str) -> dict:
    D = designs()
    if design not in D:
        raise HTTPException(404, f"unknown design {design}")
    w, sh = _world()
    q = parse(text, user)
    version, _ = release(D[design])
    a = answer(w, q, design, D[design], version, agents(), sh)
    return {"question": text, "type": q.type, "user": user, "design": design, "version": version, "answer": a.text,
            "trajectory": [{"agent": e[0], "step": e[1], "detail": e[2]} for e in a.events],
            "tool_calls": [{"tool": c.tool, "args": c.args, "ok": c.ok, "error": c.error} for c in a.calls],
            "cost_usd": round(a.cost_usd, 6), "latency_s": round(a.latency_s, 2),
            "injections_removed": a.injections_removed, "verifier_retries": a.verifier_retries,
            "words_cut": a.words_cut}


@app.get("/health")
def health() -> dict:
    return {"ok": True}


@app.post("/ask")
def ask(body: AskIn) -> dict:
    return ask_question(body.question, body.user, body.design)


@app.get("/report")
def report() -> dict:
    p = ROOT / "web" / "public" / "data" / "report.json"
    if not p.exists():
        raise HTTPException(404, "run `aaa report` first")
    return json.loads(p.read_text(encoding="utf-8"))
