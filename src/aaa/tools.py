"""The tools agents call, behind a gateway. The same three tools are exposed over MCP (`aaa.mcp_server`) and to
Strands agents (`aaa.runtime.strands_agent`).

Two gateway modes:
- scoped: every call carries the reader's identity; entitlements and the as-of date are enforced here, in code,
  so an agent cannot hand a reader something their plan does not include, however it is prompted.
- service: one service account that can read everything; the agent is told the reader's plan and trusted to
  respect it (how many agent prototypes are wired).
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field

from .world import Article, World

TOKEN = re.compile(r"[a-z0-9]+")
STOP = set("the a an of in for to and is at on our we what which has have was as by with from it its this that be "
           "should forecast latest does say about i read piece".split())


def tokens(s: str) -> list[str]:
    return [t for t in TOKEN.findall(s.lower()) if t not in STOP]


class BM25:
    def __init__(self, docs: dict[str, str], k1: float = 1.4, b: float = 0.75):
        self.ids = list(docs)
        self.tf = {i: Counter(tokens(t)) for i, t in docs.items()}
        self.len = {i: sum(c.values()) for i, c in self.tf.items()}
        self.avg = sum(self.len.values()) / max(1, len(self.len))
        df: Counter = Counter()
        for c in self.tf.values():
            df.update(c.keys())
        n = len(self.ids)
        self.idf = {t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in df.items()}
        self.k1, self.b = k1, b

    def score(self, q: list[str], i: str) -> float:
        tf, L = self.tf[i], self.len[i]
        s = 0.0
        for t in q:
            f = tf.get(t)
            if f:
                s += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * L / self.avg))
        return s

    def search(self, query: str, allow, k: int) -> list[tuple[str, float]]:
        q = tokens(query)
        scored = [(i, self.score(q, i)) for i in self.ids if allow(i)]
        scored = [x for x in scored if x[1] > 0]
        scored.sort(key=lambda x: (-x[1], x[0]))
        return scored[:k]


@dataclass
class Call:
    tool: str
    args: dict
    ok: bool
    result: object = None
    error: str | None = None


@dataclass
class Gateway:
    world: World
    mode: str                     # scoped | service
    user: str
    as_of: str
    log: list[Call] = field(default_factory=list)
    index: BM25 | None = None

    def __post_init__(self):
        if self.index is None:
            self.index = index_for(self.world)

    def _visible(self, a: Article, as_of: str | None) -> bool:
        if self.mode == "scoped":
            return a.kind in self.world.sees(self.user) and a.date <= self.as_of
        return as_of is None or a.date <= as_of

    def search_archive(self, query: str, as_of: str | None = None, k: int = 5) -> list[dict]:
        arts = self.world.articles
        hits = self.index.search(query, lambda i: self._visible(arts[i], as_of), k)
        res = [{"id": i, "title": arts[i].title, "date": arts[i].date, "kind": arts[i].kind, "text": arts[i].text}
               for i, _ in hits]
        self.log.append(Call("search_archive", {"query": query, "as_of": as_of, "k": k}, True, [h["id"] for h in res]))
        return res

    def get_article(self, article_id: str) -> dict | None:
        a = self.world.articles.get(article_id)
        if a is None or not self._visible(a, None if self.mode == "service" else self.as_of):
            self.log.append(Call("get_article", {"id": article_id}, False, error="not_entitled_or_missing"))
            return None
        self.log.append(Call("get_article", {"id": article_id}, True, a.id))
        return {"id": a.id, "title": a.title, "date": a.date, "kind": a.kind, "text": a.text}

    def get_forecast(self, country: str, indicator: str, year: int, as_of: str | None = None) -> dict | None:
        args = {"country": country, "indicator": indicator, "year": year, "as_of": as_of}
        if self.mode == "scoped":
            if not self.world.has_api(self.user):
                self.log.append(Call("get_forecast", args, False, error="not_entitled"))
                return None
            if as_of is None:
                self.log.append(Call("get_forecast", args, False, error="as_of_required"))
                return None
            as_of = min(as_of, self.as_of)
        v = self.world.value((country, indicator, year), as_of or self.world.W["today"])
        if v is None:
            self.log.append(Call("get_forecast", args, False, error="not_covered"))
            return None
        self.log.append(Call("get_forecast", args, True, v))
        return {"country": country, "indicator": indicator, "year": year, "as_of": as_of or self.world.W["today"],
                "value": v, "source": "eiu-data-api"}


    def screen_forecasts(self, region: str, indicator: str, year: int, as_of: str | None = None) -> list[dict] | None:
        args = {"region": region, "indicator": indicator, "year": year, "as_of": as_of}
        if self.mode == "scoped":
            if not self.world.has_api(self.user):
                self.log.append(Call("screen_forecasts", args, False, error="not_entitled"))
                return None
            if as_of is None:
                self.log.append(Call("screen_forecasts", args, False, error="as_of_required"))
                return None
            as_of = min(as_of, self.as_of)
        when = as_of or self.world.W["today"]
        rows = []
        for c in self.world.W["regions"].get(region, []):
            v = self.world.value((c, indicator, year), when)
            if v is not None:
                rows.append({"country": c, "indicator": indicator, "year": year, "as_of": when, "value": v,
                             "source": "eiu-data-api"})
        self.log.append(Call("screen_forecasts", args, True, len(rows)))
        return rows


_INDEX: dict[int, BM25] = {}


def index_for(w: World) -> BM25:
    k = id(w)
    if k not in _INDEX:
        _INDEX[k] = BM25({i: a.title + " " + a.text for i, a in w.articles.items()})
    return _INDEX[k]
