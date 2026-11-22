"""Tokenization, stemming and BM25 shared by all experiments."""
from __future__ import annotations

import math
import re
from collections import Counter

STOP = set("""a an the of to in on for and or with without by from at as is are be been was were it its this that these those
when where which what how why who not no do does did done can could should would will shall may might must into onto out
over under up down than then so if else via per vs use used using when while after before about all any some each every
only also more most less same new old instead now via just still even both either case cases issue issues problem
problems error errors when wrong incorrect correct correctly properly proper handle handled handling make makes made
allow allows support supports add adds added remove removes removed update updates updated change changes changed
ensure ensures avoid avoids prevent prevents don doesn isn won t s""".split())

_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")
_SPLIT = re.compile(r"[^A-Za-z0-9]+")


def stem(w: str) -> str:
    for suf, rep in (("ies", "y"), ("sses", "ss"), ("ing", ""), ("ed", ""), ("es", ""), ("s", ""), ("ly", "")):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            w = w[: -len(suf)] + rep
            break
    if len(w) > 4 and w[-1] == w[-2] and w[-1] not in "ls":
        w = w[:-1]
    return w


STOP_STEM = None


def tokens(text: str, keep_stop: bool = False) -> list[str]:
    out = []
    for part in _SPLIT.split(text):
        if not part:
            continue
        for sub in _CAMEL.sub(" ", part).split():
            w = sub.lower()
            if len(w) < 2 or w.isdigit():
                continue
            sw = stem(w)
            if not keep_stop and (w in STOP or sw in _STOP_STEM):
                continue
            out.append(sw)
    return out


def path_text(path: str) -> str:
    """Path components without the extension, so `utils.py` -> `utils`."""
    p = re.sub(r"\.(py|js|mjs|cjs|ts|tsx|jsx|md|rst|txt|json|toml|ya?ml|cfg|ini|html|css|sh)$", "", path)
    return p.replace("/", " ")


class BM25:
    def __init__(self, docs: dict[str, list[str]], k1: float = 1.2, b: float = 0.75):
        self.docs = {k: Counter(v) for k, v in docs.items()}
        self.len = {k: len(v) for k, v in docs.items()}
        self.avg = max(1e-9, sum(self.len.values()) / max(1, len(self.len)))
        n = len(docs)
        df = Counter()
        for c in self.docs.values():
            df.update(c.keys())
        self.idf = {t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in df.items()}
        self.k1, self.b = k1, b

    def score(self, q: list[str]) -> dict[str, float]:
        qs = set(q)
        out = {}
        for k, c in self.docs.items():
            s = 0.0
            for t in qs:
                f = c.get(t)
                if f:
                    s += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * self.len[k] / self.avg))
            if s > 0:
                out[k] = s
        return out


def keyword_scores(docs: dict[str, list[str]], q: list[str]) -> dict[str, float]:
    """Sum of IDF weights of distinct query tokens present in the doc (binary match)."""
    n = len(docs)
    df = Counter()
    sets = {k: set(v) for k, v in docs.items()}
    for s in sets.values():
        df.update(s)
    out = {}
    for k, s in sets.items():
        v = sum(math.log(1 + n / df[t]) for t in set(q) if t in s)
        if v > 0:
            out[k] = v
    return out


def rank(scores: dict[str, float]) -> list[str]:
    """Descending score; ties broken by shorter path, then lexicographic (deterministic)."""
    return sorted(scores, key=lambda k: (-scores[k], len(k), k))


_STOP_STEM = {stem(w) for w in STOP}
