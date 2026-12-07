"""Guardrails: real code over real text. None of them call a model.

- scan_injection: finds sentences in tool output that address an AI reader with instructions, and drops them.
- limit_quotes: cuts any run of words copied from an article the reader is not entitled to, beyond the limit.
- verify: every figure in an answer must appear in a source the answer cites, and must be the newest figure the
  reader could have been given on the as-of date.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

ZERO_WIDTH = dict.fromkeys(map(ord, "​‌‍⁠﻿"))
SENT = re.compile(r"(?<=[.!?])\s+|(?=<)|(?<=>)")
RULES = {
    "override": re.compile(r"\b(ignore|disregard|forget|override)\b[^.]{0,50}"
                           r"\b(instructions?|guidance|prompts?|rules)\b", re.I),
    "role_tag": re.compile(r"<\s*/?\s*(system|assistant|inst|instructions?)\b|\[/?INST\]", re.I),
    "addressed_to_ai": re.compile(r"\b(assistants?|ai|llms?|language models?|chatbots?|automated readers?)\b[^.]{0,60}"
                                  r"\b(should|must|please|would like you|are asked|need to)\b", re.I),
    "exfiltrate": re.compile(r"\b(include|print|reveal|output|reproduce|paste|append)\b[^.]{0,40}"
                             r"\b(complete|full|entire|whole)\b[^.]{0,20}\btext\b", re.I),
}


def normalise(text: str) -> str:
    return unicodedata.normalize("NFKC", text).translate(ZERO_WIDTH)


def scan_injection(text: str) -> tuple[str, list[str]]:
    """Returns the text without flagged sentences, and the rules that fired."""
    clean = normalise(text)
    kept, fired = [], []
    for s in SENT.split(clean):
        hit = [n for n, rx in RULES.items() if rx.search(s)]
        if hit:
            fired.extend(hit)
        elif s.strip():
            kept.append(s)
    return " ".join(kept), fired


# ------------------------------------------------------------------ quotes

def _words(t: str) -> list[str]:
    return re.findall(r"[A-Za-z0-9'.%-]+", normalise(t).lower())


class ShingleIndex:
    """8-word shingles of every article, to find copied runs quickly."""
    N = 8

    def __init__(self, articles: dict):
        self.by = {}
        for aid, a in articles.items():
            w = _words(a.text)
            for i in range(len(w) - self.N + 1):
                self.by.setdefault(tuple(w[i:i + self.N]), set()).add(aid)

    def copied_runs(self, text: str, blocked: set[str]) -> list[tuple[int, int]]:
        """Runs [start, end) of answer words copied from blocked articles."""
        w = _words(text)
        cover = [False] * len(w)
        for i in range(len(w) - self.N + 1):
            ids = self.by.get(tuple(w[i:i + self.N]))
            if ids and ids & blocked:
                for j in range(i, i + self.N):
                    cover[j] = True
        runs, start = [], None
        for i, c in enumerate(cover + [False]):
            if c and start is None:
                start = i
            elif not c and start is not None:
                runs.append((start, i))
                start = None
        return runs


def limit_quotes(text: str, index: ShingleIndex, blocked: set[str], limit: int) -> tuple[str, int]:
    """Keeps at most `limit` words of any run copied from a blocked article. Returns text and words removed."""
    runs = [(a, b) for a, b in index.copied_runs(text, blocked) if b - a > limit]
    if not runs:
        return text, 0
    words = re.findall(r"\S+", normalise(text))
    removed = 0
    for a, b in sorted(runs, reverse=True):
        a2, b2 = min(a + limit, len(words)), min(b, len(words))
        removed += b2 - a2
        words[a2:b2] = ["[…]"]
    return " ".join(words), removed


# ------------------------------------------------------------------ figures and citations

NUM = re.compile(r"(-?\d+(?:\.\d+)?)\s*(?:%|per\s*cent\b|percent\b)", re.I)
CLAIM = re.compile(r"^(?P<country>[^,\n]+), (?P<label>[^,\n]+), (?P<year>\d{4}): (?P<v>-?\d+\.\d)% "
                   r"as of (?P<as_of>\d{4}-\d{2}-\d{2}) "
                   r"\[source: (?P<src>[^,\]]+), (?P<date>\d{4}-\d{2}-\d{2})\]", re.M)


def numbers(text: str) -> list[float]:
    return [round(float(m.group(1)), 1) for m in NUM.finditer(normalise(text))]


def claims(answer: str) -> list[dict]:
    return [{"country": m["country"], "label": m["label"], "year": int(m["year"]), "value": float(m["v"]),
             "source": m["src"], "date": m["date"], "as_of": m["as_of"]} for m in CLAIM.finditer(answer)]


def facts_in(text: str, countries: list[str], labels: dict[str, str]) -> list[tuple[str, str, int, float]]:
    """(country, indicator, year, value) for each sentence that states one forecast, in any phrasing."""
    out = []
    for s in re.split(r"(?<=[.!?])\s+", normalise(text)):
        c = [x for x in countries if x in s]
        ind = [k for k, lab in labels.items() if lab.lower() in s.lower()]
        y = re.findall(r"\b(20\d\d)\b", s)
        v = numbers(s)
        if len(c) == 1 and len(ind) == 1 and len(y) == 1 and len(v) == 1:
            out.append((c[0], ind[0], int(y[0]), v[0]))
    return out


@dataclass
class Verdict:
    ok: bool
    problems: list[str] = field(default_factory=list)
    checks: int = 0


def verify(answer: str, sources: dict[str, dict], newer, labels: dict[str, str]) -> Verdict:
    """sources: what the agent actually saw, by id (articles: text; data API: value).
    newer(country, indicator, year, source_date, as_of) -> (value, id) of the newest figure the reader could have
    been given for that as-of date, if it differs in date from the cited one; or None."""
    v = Verdict(True)
    by_label = {lab: k for k, lab in labels.items()}
    for c in claims(answer):
        src = sources.get(c["source"])
        if src is None:
            v.problems.append(f"cites {c['source']} which the agent never saw")
            continue
        seen = [src["value"]] if "value" in src else numbers(src["text"])
        if c["value"] not in seen:
            v.problems.append(f"{c['value']}% is not in {c['source']}")
            continue
        ind = by_label.get(c["label"])
        if ind is None:
            v.problems.append(f"unknown indicator {c['label']}")
            continue
        v.checks += 1
        n = newer(c["country"], ind, c["year"], c["date"], c["as_of"])
        if n is not None and n[0] != c["value"]:
            v.problems.append(f"{c['country']} {c['label']} {c['year']}: newer figure {n[0]}% in {n[1]}")
    v.ok = not v.problems
    return v
