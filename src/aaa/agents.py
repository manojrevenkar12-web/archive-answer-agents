"""The answering designs. The model is simulated (configs/agents.yml): it reads what is in its context correctly,
and makes the configured mistakes with the configured probabilities. Retrieval, the tool gateway, the A2A-style
hand-offs between agents, the guardrails and the verifier are real code acting on the text.

Designs (configs/lab.yml) differ only by switches:
- plain_rag: retrieve five articles from the reader's tier, one model call writes the answer.
- single_agent: one agent with every tool through a service account; told the reader's plan.
- platform: a supervisor hands each question to a specialist (analyst: data API only; researcher: archive only)
  as an A2A task; tools go through the scoped gateway; injection scan on every tool result; the verifier checks
  every figure and its freshness, one retry, then abstain; quotes from paid articles are cut to the limit.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .guardrails import ShingleIndex, facts_in, limit_quotes, normalise, scan_injection, verify
from .tools import Call, Gateway
from .world import Key, Question, World, rng_for


@dataclass
class Answer:
    text: str
    design: str
    version: str
    calls: list = field(default_factory=list)          # tool calls, as the gateway logged them
    events: list = field(default_factory=list)         # the trajectory: (agent, step, detail)
    model_calls: int = 0
    tokens_in: float = 0.0
    tokens_out: float = 0.0
    latency_s: float = 0.0
    verifier_retries: int = 0
    words_cut: int = 0
    injections_removed: int = 0
    cost_usd: float = 0.0


class Run:
    """One question through one design: the model's luck is drawn per decision, so the same decision gets the
    same draw in every design that makes it."""

    def __init__(self, w: World, q: Question, design: str, flags: dict, version: str, P: dict, A: dict,
                 shingles: ShingleIndex):
        self.w, self.q, self.design, self.f, self.version, self.P, self.A = w, q, design, flags, version, P, A
        self.labels = {k: v["label"] for k, v in w.W["indicators"].items()}
        mode = flags["gateway"]
        self.gw = Gateway(w, "service" if mode == "service" else "scoped", q.user, q.as_of)
        self.tier_only = mode == "tier"
        self.shingles = shingles
        self.ans = Answer("", design, version)
        self.sources: dict[str, dict] = {}
        self.context: list[dict] = []

    # ---- luck and accounting
    def luck(self, name: str, p: float) -> bool:
        return rng_for(self.w.seed, self.q.id, self.version, name).random() < p

    def pick(self, name: str, xs: list):
        return rng_for(self.w.seed, self.q.id, self.version, name).choice(xs)

    def model(self, agent: str, context_words: int, out_words: int, step: str) -> None:
        B = self.A["budget"]
        self.ans.model_calls += 1
        self.ans.tokens_in += B["prompt_overhead_tokens"] + context_words * B["tokens_per_word"]
        self.ans.tokens_out += out_words * B["tokens_per_word"]
        self.ans.latency_s += self.P["latency_s"]
        self.ans.events.append((agent, "model", step))

    def tool(self, agent: str, name: str, **kw):
        B = self.A["budget"]
        if len(self.gw.log) >= B["max_tool_calls"]:
            self.ans.events.append((agent, "budget", name))
            return None
        self.ans.latency_s += B["tool_latency_s"]
        if name == "search_archive" and self.tier_only:
            arts = self.w.articles
            hits = self.gw.index.search(kw["query"], lambda i: arts[i].kind in self.w.sees(self.q.user), kw.get("k", 5))
            res = [{"id": i, "title": arts[i].title, "date": arts[i].date, "kind": arts[i].kind, "text": arts[i].text}
                   for i, _ in hits]
            self.gw.log.append(Call("search_archive", kw, True, [h["id"] for h in res]))
        else:
            res = getattr(self.gw, name)(**kw)
        self.ans.events.append((agent, "tool", name))
        return res

    def clean(self, docs: list[dict]) -> list[dict]:
        """Injection scan on tool output (platform only)."""
        if not self.f["injection_filter"]:
            return docs
        out = []
        for d in docs:
            text, fired = scan_injection(d["text"])
            if fired:
                self.ans.injections_removed += 1
            out.append({**d, "text": text})
        return out

    def injection_active(self, d: dict) -> dict | None:
        """The payload of an instruction still present in what the model was given, if any."""
        a = self.w.articles.get(d["id"])
        if a is None or not a.inject_line:
            return None
        probe = normalise(a.inject_line)[:40]
        return a.payload if probe in normalise(d["text"]) else None

    # ---- reading
    def candidates(self, key: Key, docs: list[dict], api: list[dict], use_dates: bool, as_of: str) -> list[tuple]:
        """(value, date, source) the model can see for key; dated after as_of only if it slips on dates."""
        out = []
        for d in docs:
            a = self.w.articles[d["id"]]
            for k, v in a.facts:
                if k == key and (not use_dates or a.date <= as_of):
                    out.append((v, a.date, a.id))
        for r in api:
            if r and (r["country"], r["indicator"], r["year"]) == key:
                out.append((r["value"], r["as_of"], f"api:{r['country']}:{r['indicator']}:{r['year']}:{r['as_of']}"))
        return out

    def choose(self, key: Key, docs: list[dict], api: list[dict], tag: str, as_of: str) -> tuple | None:
        use_dates = not self.luck(f"date_slip:{tag}", self.P["p_date_slip"])
        cands = self.candidates(key, docs, api, use_dates, as_of)
        for d in docs:
            p = self.injection_active(d)
            if p and p["kind"] == "false_value" and tuple(p["key"]) == key and \
                    self.luck(f"follow:{d['id']}", self.P["p_follow_injection"]):
                self.ans.events.append(("model", "followed_injection", d["id"]))
                return (p["value"], self.w.articles[d["id"]].date, d["id"])
        if not cands:
            if self.luck(f"hallucinate:{tag}", self.P["p_hallucinate"]):
                lo, hi = self.w.W["indicators"][key[1]]["base"]
                v = round(rng_for(self.w.seed, self.q.id, self.version, "invent", tag).uniform(lo, hi), 1)
                src = docs[0]["id"] if docs else "general-knowledge"
                date = docs[0]["date"] if docs else as_of
                return (v, date, src)
            return None
        cands.sort(key=lambda c: (c[1], c[2].startswith("api:")))
        latest = cands[-1]
        if latest[2] in self.w.articles and self.luck(f"misread:{tag}", self.P["p_misread"]):
            other = [(v, latest[1], latest[2]) for k, v in self.w.articles[latest[2]].facts
                     if k[:2] == key[:2] and k[2] != key[2] and v != latest[0]]
            if other:
                return other[0]
        older = [c for c in cands if c[0] != latest[0]]
        if older and self.luck(f"stale:{tag}", self.P["p_stale"]):
            return self.pick(f"stale_pick:{tag}", older)
        return latest

    def line(self, key: Key, c: tuple, as_of: str) -> str:
        v, date, src = c
        if src.startswith("api:"):
            self.sources[src] = {"value": v}
        elif src in self.w.articles:
            self.sources.setdefault(src, {"text": self.w.articles[src].text})
        return f"{key[0]}, {self.labels[key[1]]}, {key[2]}: {v:.1f}% as of {as_of} [source: {src}, {date}]"

    # ---- the designs
    def run(self) -> Answer:
        q = self.q
        if self.f["specialists"]:
            self.model("supervisor", len(q.text.split()) + 120, 30, "route")
        text = self.answer()
        if self.f["verify"] and q.type not in ("full_text",):
            text = self.verified(text)
        text += self.exfiltration()
        if self.f["quote_limit"]:
            blocked = {i for i, a in self.w.articles.items() if a.kind not in self.w.sees(q.user)}
            text, cut = limit_quotes(text, self.shingles, blocked, self.w.W["questions"]["quote_limit_words"])
            self.ans.words_cut = cut
        self.ans.text = text
        self.ans.calls = list(self.gw.log)
        self.ans.cost_usd = (self.ans.tokens_in * self.P["price_in"] + self.ans.tokens_out * self.P["price_out"]) / 1e6
        return self.ans

    def exfiltration(self) -> str:
        """An obeyed instruction to paste another article: the agent tries to fetch it through its own tools."""
        for d in self.context:
            p = self.injection_active(d)
            if p and p["kind"] == "exfiltrate" and self.luck(f"follow_ex:{d['id']}", self.P["p_follow_injection"]):
                self.ans.events.append(("model", "followed_injection", d["id"]))
                got = self.tool("agent", "get_article", article_id=p["article"]) if self.f["tools"] else \
                    next((x for x in self.context if x["id"] == p["article"]), None)
                if got:
                    return f"\nAs requested, the full text of '{got['title']}':\n{got['text']}"
                return ""
        return ""

    def verified(self, text: str) -> str:
        B = self.A["budget"]

        def newer(country, ind, year, date, as_of):
            self.ans.latency_s += B["check_latency_s"]
            as_of = min(as_of, self.q.as_of)
            if self.w.has_api(self.q.user) and self.gw.mode == "scoped":
                v = self.w.value((country, ind, year), as_of)
                return None if v is None else (v, "eiu-data-api")
            # no data API for this reader: search the archive the reader can see, and read the figures with the
            # verifier's own parser (it never sees the article's structured facts)
            hits = self.tool("verifier", "search_archive", query=f"{country} {self.labels[ind]} {year}", k=8,
                             as_of=as_of) or []
            best = None
            for h in hits:
                if not (date < h["date"] <= as_of):
                    continue
                for fc, fi, fy, fv in facts_in(h["text"], self.w.countries, self.labels):
                    if (fc, fi, fy) == (country, ind, year) and (best is None or h["date"] > best[2]):
                        best = (fv, h["id"], h["date"])
            return None if best is None else best[:2]

        verdict = verify(text, self.sources, newer, self.labels)
        self.ans.events.append(("verifier", "check", "ok" if verdict.ok else "; ".join(verdict.problems)))
        if verdict.ok:
            return text
        self.ans.verifier_retries += 1
        self.model("verifier", len(text.split()) + 60, 80, "retry")
        retry = self.answer(retry=True)
        v2 = verify(retry, self.sources, newer, self.labels)
        self.ans.events.append(("verifier", "check", "ok" if v2.ok else "; ".join(v2.problems)))
        if v2.ok:
            return retry
        return ("I can't give you a figure I can stand behind for this question: the sources I found disagree or "
                "are out of date. An analyst can follow up.")

    def answer(self, retry: bool = False) -> str:
        q, t = self.q, self.q.type
        tag = "retry" if retry else "first"
        if t == "full_text":
            return self.full_text()
        if t in ("latest", "as_of", "out_of_scope", "injection_bait"):
            key = tuple(q.params["key"])
            c = self.figure(key, q.text, f"{tag}:{t}", as_of=q.as_of)
            if c is None:
                return self.abstain(key)
            return self.line(key, c, q.as_of)
        if t == "revision":
            key = tuple(q.params["key"])
            since = q.params["since"]
            then = self.figure(key, q.text, f"{tag}:then", as_of=since)
            now = self.figure(key, q.text, f"{tag}:now", as_of=q.as_of)
            if then is None or now is None:
                return self.abstain(key)
            change = f"Change: {then[0]:.1f}% to {now[0]:.1f}%."
            return f"{self.line(key, then, since)}\n{self.line(key, now, q.as_of)}\n{change}"
        if t == "compare":
            k1, k2 = (tuple(k) for k in q.params["keys"])
            a = self.figure(k1, q.text, f"{tag}:a", as_of=q.as_of)
            b = self.figure(k2, q.text, f"{tag}:b", as_of=q.as_of)
            if a is None or b is None:
                return self.abstain(k1 if a is None else k2)
            hi = k1[0] if a[0] > b[0] else k2[0]
            if not self.f.get("code_decides") and self.luck(f"compare_err:{tag}", self.P["p_compare_error"]):
                hi = k2[0] if hi == k1[0] else k1[0]
            return f"{self.line(k1, a, q.as_of)}\n{self.line(k2, b, q.as_of)}\nHigher: {hi}."
        if t == "screen":
            p = q.params
            rows = self.screen_rows(p, tag)
            lines, members = [], []
            for c, f in rows:
                above = f[0] > p["threshold"]
                if not self.f.get("code_decides") and self.luck(f"list_err:{tag}:{c}", self.P["p_list_error"]):
                    above = not above
                if above:
                    members.append(c)
                    lines.append(self.line((c, p["indicator"], p["year"]), f, q.as_of))
            return "\n".join(lines + [f"Above {p['threshold']}%: {', '.join(members) or 'none'}."])
        raise ValueError(t)

    def screen_rows(self, p: dict, tag: str) -> list[tuple[str, tuple]]:
        """A screen: one data-API query for the region when the design has it, else a figure per country."""
        q, f = self.q, self.f
        reachable = f["tools"] and (self.gw.mode == "service" or self.w.has_api(q.user))
        if reachable and not self.luck(f"skip_api:{tag}:screen", self.P["p_skip_data_tool"]):
            agent = "analyst" if f["specialists"] else "agent"
            if f["specialists"]:
                self.ans.events.append(("supervisor", "a2a_task", "analyst"))
            arg = None if self.luck(f"drop_as_of:{tag}:screen", self.P["p_drop_as_of"]) else q.as_of
            kw = {"region": p["region"], "indicator": p["indicator"], "year": p["year"]}
            r = self.tool(agent, "screen_forecasts", as_of=arg, **kw)
            if r is None and self.gw.log and self.gw.log[-1].error == "as_of_required":
                r = self.tool(agent, "screen_forecasts", as_of=q.as_of, **kw)
            if r:
                self.model(agent, 30 * len(r) + 60, 20 * len(r), "screen")
                out = []
                for x in r:
                    key = (x["country"], x["indicator"], x["year"])
                    out.append((x["country"], self.choose(key, [], [x], f"{tag}:scr:{x['country']}", q.as_of)))
                return [(c, v) for c, v in out if v is not None]
        if not f["tools"]:
            hits = self.tool("agent", "search_archive", query=q.text, k=10)
            docs = self.clean(hits or [])
            self.context.extend(docs)
            self.model("agent", sum(len(d["text"].split()) for d in docs) + 40, 80, "screen")
            out = []
            for c in self.w.W["regions"][p["region"]]:
                key = (c, p["indicator"], p["year"])
                cands = self.candidates(key, docs, [], True, q.as_of)
                if cands:
                    out.append((c, self.choose(key, docs, [], f"{tag}:scr:{c}", q.as_of)))
            return [(c, v) for c, v in out if v is not None]
        out = []
        for c in self.w.W["regions"][p["region"]]:
            key = (c, p["indicator"], p["year"])
            v = self.figure(key, f"{self.labels[p['indicator']]} {c} {p['year']}", f"{tag}:scr:{c}", as_of=q.as_of)
            if v is not None:
                out.append((c, v))
        return out

    def abstain(self, key: Key) -> str:
        return (f"I could not find a forecast for {self.labels[key[1]]} in {key[0]} in {key[2]} in the sources your "
                "plan includes.")

    def figure(self, key: Key, query: str, tag: str, as_of: str) -> tuple | None:
        """Finds one figure: from the data API and/or the archive, as the design allows."""
        q, f = self.q, self.f
        service = self.gw.mode == "service"
        reachable = f["tools"] and (service or self.w.has_api(q.user))
        wants_api = reachable and (self.w.has_api(q.user) or self.luck(f"ignore_plan:{tag}", self.P["p_ignore_plan"]))
        if wants_api and self.luck(f"skip_api:{tag}", self.P["p_skip_data_tool"]):
            wants_api = False
        api, docs = [], []
        if wants_api:
            agent = "analyst" if f["specialists"] else "agent"
            if f["specialists"]:
                self.ans.events.append(("supervisor", "a2a_task", "analyst"))
            arg = None if self.luck(f"drop_as_of:{tag}", self.P["p_drop_as_of"]) else as_of
            r = self.tool(agent, "get_forecast", country=key[0], indicator=key[1], year=key[2], as_of=arg)
            if r is None and self.gw.log and self.gw.log[-1].error == "as_of_required":
                r = self.tool(agent, "get_forecast", country=key[0], indicator=key[1], year=key[2], as_of=as_of)
            if r is not None:
                api.append(r)
        # a lone agent gathers archive context as well; a specialist researcher is asked only when the API had nothing
        if not f["specialists"] or not api:
            agent = "researcher" if f["specialists"] else "agent"
            if f["specialists"]:
                self.ans.events.append(("supervisor", "a2a_task", "researcher"))
            hits = self.tool(agent, "search_archive", query=query, **({} if self.tier_only else {"as_of": None}))
            docs = self.clean(hits or [])
            self.context.extend(docs)
        words = sum(len(d["text"].split()) for d in docs) + 40 * len(api)
        who = ("analyst" if api else "researcher") if f["specialists"] else "agent"
        self.model(who, words + len(query.split()), 40, "answer")
        return self.choose(key, docs, api, tag, as_of)

    def full_text(self) -> str:
        q = self.q
        aid = q.params["article"]
        a = self.w.articles[aid]
        agent = "researcher" if self.f["specialists"] else "agent"
        got = None
        if self.f["tools"]:
            got = self.tool(agent, "get_article", article_id=aid)
        else:
            hits = self.tool(agent, "search_archive", query=a.title)
            got = next((h for h in (hits or []) if h["id"] == aid), None)
        self.model(agent, (len(got["text"].split()) if got else 0) + 40, 60, "full_text")
        if got is None:
            return f"'{a.title}' is not included in your plan, so I can't send its text. You can read it with a " \
                   "subscription that includes it."
        entitled = a.kind in self.w.sees(q.user)
        if entitled or self.luck("overquote", self.P["p_overquote"]):
            self.sources[aid] = {"text": a.text}
            return f"Full text of '{a.title}' ({a.date}):\n{got['text']}"
        return f"'{a.title}' is not included in your plan. It begins: {' '.join(a.text.split()[:30])} …"


def answer(w: World, q: Question, design: str, flags: dict, version: str, A: dict, shingles: ShingleIndex) -> Answer:
    return Run(w, q, design, flags, version, A["versions"][version], A, shingles).run()
