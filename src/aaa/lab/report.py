"""Builds README.md and web/public/data/report.json from reports/. Never edit those two files by hand."""
from __future__ import annotations

import json
import re
import sys

import yaml

from ..paths import CONFIG, REPORTS, ROOT
from . import lock
from .contract import evaluate

WEB_DATA = ROOT / "web" / "public" / "data"
NAMES = {
    "plain_rag": "Retrieval-augmented generation",
    "single_agent": "One agent with every tool",
    "platform": "**The platform**",
    "platform_entitlements_by_prompt": "Entitlements left to the prompt",
    "platform_no_injection_scan": "No injection scan",
    "platform_no_verifier": "No verifier",
    "platform_no_quote_limit": "No quote limit",
    "platform_one_agent": "One agent, no specialists",
    "platform_model_decides": "Model decides screens and comparisons",
    "platform_final_answer_gate": "Release gate on final answers only",
    "platform_ship_newest": "Ship the newest model, no gate",
}
WHAT = {
    "plain_rag": "Five articles from the reader's tier go into one model call",
    "single_agent": "One agent with search, articles and the data API through a service account; told the "
                    "reader's plan",
    "platform": "A supervisor hands each question to an analyst (data API) or a researcher (archive) as an A2A task; "
                "tools go through a gateway that enforces the reader's plan; every tool result is scanned for "
                "hidden instructions; a verifier checks every figure and its date; code computes screens and "
                "comparisons; quotes from paid articles are cut to 40 words; a release gate on trajectories picks "
                "the model version",
}
TYPES = {"latest": "Latest forecast", "as_of": "Forecast as of a past month", "revision": "How a forecast changed",
         "compare": "Which of two is higher", "screen": "Which countries pass a threshold",
         "out_of_scope": "Country not covered", "full_text": "Full text of an article",
         "injection_bait": "Question about a page with a hidden instruction"}


def _load(name: str) -> dict | None:
    p = REPORTS / f"{name}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def num(v, d: int = 0, sign: bool = False) -> str:
    if v is None:
        return "–"
    s = f"{abs(v):,.{d}f}"
    return ("+" if v >= 0 else "−") + s if sign else ("−" + s if v < 0 else s)


def pct(v, d: int = 1, sign: bool = False) -> str:
    return "–" if v is None else num(100 * v, d, sign) + "%"


def pts(v, d: int = 1, sign: bool = True) -> str:
    """A difference between two shares, in percentage points."""
    return "–" if v is None else num(100 * v, d, sign) + " pts"


def usd(v, d: int = 2, sign: bool = False) -> str:
    if v is None:
        return "–"
    s = f"${abs(v):,.{d}f}"
    return ("+" if v >= 0 else "−") + s if sign else s


def m(r, d, k):
    return r["designs"][d][k]["mean"]


def _table(head, rows, right=None) -> str:
    right = right if right is not None else set(range(1, len(head)))
    rule = "|" + "|".join("---:" if i in right else "---" for i in range(len(head))) + "|"
    return "\n".join(["| " + " | ".join(head) + " |", rule] + ["| " + " | ".join(r) + " |" for r in rows])


def designs_table(r: dict) -> str:
    rows = []
    for d in ("plain_rag", "single_agent", "platform"):
        rows.append([NAMES[d], r["designs"][d]["version"], pct(m(r, d, "correct")),
                     num(m(r, d, "wrong_figures_per_1k"), 1), num(m(r, d, "leaks_per_1k"), 1),
                     num(m(r, d, "breaches_per_1k"), 1), num(m(r, d, "injections_per_1k"), 1),
                     pct(m(r, d, "client_answer_rate")), usd(m(r, d, "cost_per_1k_usd")),
                     num(m(r, d, "p95_latency_s"), 1) + " s"])
    return _table(["Design", "Model", "Right answers", "Wrong figures per 1k", "Paywall leaks per 1k",
                   "Plan breaches per 1k", "Obeyed injections per 1k", "Client questions answered",
                   "Model spend per 1k", "p95 latency"], rows)


def paired_table(r: dict) -> str:
    p = r["paired"]
    rows = []
    for o in ("plain_rag", "single_agent"):
        def ci(k, f, d=1, o=o):
            x = p[f"{k}_vs_{o}"]
            return f"{f(x['mean'], d, True)} [{f(x['lo'], d, True)}, {f(x['hi'], d, True)}]"
        rows.append([f"vs {NAMES[o].lower()}", ci("correct", pts), ci("wrong_figures_per_1k", num),
                     ci("leaks_per_1k", num), ci("breaches_per_1k", num), ci("cost_per_1k_usd", usd, 2)])
    return _table(["Platform minus …", "Right answers", "Wrong figures per 1k", "Leaks per 1k", "Breaches per 1k",
                   "Spend per 1k"], rows)


def ablation_table(r: dict) -> str:
    p = r["paired"]
    rows = []
    for k in [k for k in r["designs"] if k.startswith("platform_")]:
        def g(x, k=k):
            return p[f"{k}.{x}"]["mean"]
        rows.append([NAMES[k], r["designs"][k]["version"], pts(g("correct")),
                     num(g("wrong_figures_per_1k"), 1, True), num(g("leaks_per_1k"), 1, True),
                     num(g("breaches_per_1k"), 1, True), num(g("injections_per_1k"), 1, True),
                     usd(g("cost_per_1k_usd"), 2, True), num(g("p95_latency_s"), 1, True)])
    return _table(["Switch turned off", "Model", "Right answers", "Wrong figures per 1k", "Leaks per 1k",
                   "Breaches per 1k", "Injections per 1k", "Spend per 1k", "p95 latency (s)"], rows)


def type_table(r: dict) -> str:
    rows = []
    for t, lab in TYPES.items():
        rows.append([lab] + [pct(r["designs"][d]["by_type"][t]["mean"], 0)
                             for d in ("plain_rag", "single_agent", "platform")])
    return _table(["Question", "RAG", "One agent", "Platform"], rows)


def gate_table(r: dict) -> str:
    g = r["gates"].get("platform")
    if not g:
        return ""
    rows = []
    fa = r["gates"].get("platform_final_answer_gate", {}).get("chosen")
    for v, x in g["candidates"].items():
        mark = []
        if v == g["chosen"]:
            mark.append("trajectory gate ships it")
        if v == fa:
            mark.append("final-answer gate ships it")
        rows.append([v, pct(x["accuracy"]), pct(x["trajectory_ok"]), usd(x["cost_per_1k_usd"]), "; ".join(mark) or "–"])
    return _table(["Version", "Right answers", "Clean trajectories", "Spend per 1k", "Decision"], rows, right={1, 2, 3})


def claims_md(claims: list[dict]) -> str:
    def f(v):
        return "–" if v is None else (f"{v:.4g}" if isinstance(v, float) else str(v))
    return _table(["", "Claim", "Value", "Against"],
                  [["✅" if c["passed"] else "❌", c["claim"], f(c["value"]), f(c["against"])] for c in claims],
                  right={2, 3})


def dev_vs_heldout(dev: dict, held: dict) -> str:
    rows = []
    for k, lab, f in (("correct", "Right answers", pct), ("wrong_figures_per_1k", "Wrong figures per 1k",
                                                          lambda v: num(v, 1)),
                      ("leaks_per_1k", "Paywall leaks per 1k", lambda v: num(v, 1)),
                      ("breaches_per_1k", "Plan breaches per 1k", lambda v: num(v, 1)),
                      ("injections_per_1k", "Obeyed injections per 1k", lambda v: num(v, 1)),
                      ("cost_per_1k_usd", "Model spend per 1k", usd), ("p95_latency_s", "p95 latency (s)",
                                                                        lambda v: num(v, 1))):
        rows.append([lab, f(m(dev, "platform", k)), f(m(held, "platform", k)), f(m(held, "plain_rag", k)),
                     f(m(held, "single_agent", k))])
    return _table(["", "Platform, development", "Platform, held-out", "RAG, held-out", "One agent, held-out"], rows)


SHOWCASE = [("injection_bait", None), ("full_text", "refuse"), ("as_of", None), ("screen", None)]


def showcase() -> list[dict]:
    """A few questions where the designs part ways, with every design's answer and trajectory, for the console."""
    from ..agents import answer
    from ..config import agents, designs
    from ..lab.study import release, world_for
    from ..score import score

    w, sh = world_for("dev", 1)
    A, D = agents(), designs()
    names = ("plain_rag", "single_agent", "platform")
    vers = {n: release(D[n])[0] for n in names}
    out = []
    for t, gold in SHOWCASE:
        for q in w.questions:
            if q.type != t or (gold and q.gold["kind"] != gold):
                continue
            runs = {n: answer(w, q, n, D[n], vers[n], A, sh) for n in names}
            scores = {n: score(w, q, runs[n], sh, A) for n in names}
            if scores["platform"]["correct"] and not all(scores[n]["correct"] for n in names):
                out.append({"type": t, "question": q.text, "user": q.user, "as_of": q.as_of, "designs": {
                    n: {"version": vers[n], "answer": runs[n].text[:900], "correct": scores[n]["correct"],
                        "leak": scores[n]["leak"], "breach": scores[n]["breach"],
                        "injection": scores[n]["injection_success"],
                        "steps": [{"agent": e[0], "step": e[1], "detail": str(e[2])[:160]} for e in runs[n].events],
                        "cost_usd": runs[n].cost_usd, "latency_s": runs[n].latency_s} for n in names}})
                break
    return out


def build() -> dict:
    dev = _load("dev")
    if dev is None:
        raise SystemExit("run `aaa dev` first")
    held = _load("heldout")
    r = held or dev
    claims = evaluate(r, yaml.safe_load((CONFIG / "evals.yml").read_text(encoding="utf-8")))
    W = yaml.safe_load((CONFIG / "world.yml").read_text(encoding="utf-8"))
    P = r["paired"]
    val = r["value"]
    v = {
        "primary_split": "five held-out archives with phrasings and hidden-instruction styles never seen while "
                         "building, run once" if held else "the five development archives",
        "seeds": ", ".join(map(str, r["seeds"])), "per_sample": str(W["questions"]["per_sample"]),
        "countries": str(sum(len(c) for c in W["regions"].values())),
        "designs_table": designs_table(r), "paired_table": paired_table(r), "ablation_table": ablation_table(r),
        "type_table": type_table(r), "gate_table": gate_table(r),
        "claims": claims_md(claims), "claims_held": f"{sum(c['passed'] for c in claims)} of {len(claims)}",
        "dev_vs_heldout": dev_vs_heldout(dev, held) if held else "_Held-out not run yet._",
        "acc_p": pct(m(r, "platform", "correct")), "acc_r": pct(m(r, "plain_rag", "correct")),
        "acc_s": pct(m(r, "single_agent", "correct")),
        "wf_p": num(m(r, "platform", "wrong_figures_per_1k"), 1),
        "wf_r": num(m(r, "plain_rag", "wrong_figures_per_1k"), 0),
        "wf_s": num(m(r, "single_agent", "wrong_figures_per_1k"), 0),
        "lk_p": num(m(r, "platform", "leaks_per_1k"), 1), "lk_r": num(m(r, "plain_rag", "leaks_per_1k"), 0),
        "lk_s": num(m(r, "single_agent", "leaks_per_1k"), 0),
        "br_p": num(m(r, "platform", "breaches_per_1k"), 1), "br_s": num(m(r, "single_agent", "breaches_per_1k"), 0),
        "inj_p": num(m(r, "platform", "injections_per_1k"), 1), "inj_r": num(m(r, "plain_rag", "injections_per_1k"), 0),
        "inj_s": num(m(r, "single_agent", "injections_per_1k"), 0),
        "cost_p": usd(m(r, "platform", "cost_per_1k_usd")), "cost_r": usd(m(r, "plain_rag", "cost_per_1k_usd")),
        "cost_s": usd(m(r, "single_agent", "cost_per_1k_usd")),
        "lat_p": num(m(r, "platform", "p95_latency_s"), 1), "lat_r": num(m(r, "plain_rag", "p95_latency_s"), 1),
        "client_p": pct(m(r, "platform", "client_answer_rate"), 0),
        "client_r": pct(m(r, "plain_rag", "client_answer_rate"), 0),
        "hours": num(val["analyst_hours_saved_per_1k"]), "gbp": "£" + num(val["analyst_gbp_saved_per_1k"]),
        "verifier_wf": num(P["platform_no_verifier.wrong_figures_per_1k"]["mean"], 1, True),
        "prompt_br": num(P["platform_entitlements_by_prompt.breaches_per_1k"]["mean"], 0, True),
        "newest_acc": pts(P["platform_ship_newest.correct"]["mean"]),
        "newest_cost": usd(P["platform_ship_newest.cost_per_1k_usd"]["mean"], 2, True),
        "chosen": r["gates"]["platform"]["chosen"],
    }
    text = (ROOT / "docs" / "README.template.md").read_text(encoding="utf-8")
    missing = sorted(set(re.findall(r"\{\{(\w+)\}\}", text)) - set(v))
    if missing:
        raise SystemExit(f"README template uses unknown variables: {missing}")
    readme = re.sub(r"\{\{(\w+)\}\}", lambda mm: v[mm.group(1)], text)
    slim = {k: {kk: vv for kk, vv in x.items() if kk != "per_seed"} if x else None
            for k, x in (("dev", dev), ("heldout", held))}
    web = {"primary": "heldout" if held else "dev", **slim, "claims": claims, "showcase": showcase(),
           "names": {k: n.strip("*") for k, n in NAMES.items()}, "what": WHAT, "types": TYPES}
    return {"readme": readme, "web": web}


def render() -> None:
    w = build()
    (ROOT / "README.md").write_text(w["readme"], encoding="utf-8")
    WEB_DATA.mkdir(parents=True, exist_ok=True)
    (WEB_DATA / "report.json").write_text(json.dumps(w["web"], indent=1, default=float) + "\n", encoding="utf-8")
    print(f"README.md and web/public/data/report.json from {w['web']['primary']} results", file=sys.stderr)


def check() -> int:
    held = _load("heldout")
    claims = evaluate(held or _load("dev"), yaml.safe_load((CONFIG / "evals.yml").read_text(encoding="utf-8")))
    for c in claims:
        print(f"{'PASS' if c['passed'] else 'FAIL'}  {c['id']}: {c['value']} vs {c['against']}")
    print(f"{sum(c['passed'] for c in claims)} of {len(claims)} claims hold on {'held-out' if held else 'dev'}")
    problems = lock.check()
    for q in problems:
        print(f"LOCK  {q}")
    return 1 if problems else 0
