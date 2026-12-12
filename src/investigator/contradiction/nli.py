"""Contradiction detection, layer 2: two text statements (requirement E).

Rules first, because an NLI model only sees the two sentences and calls "revenue was $92.3 billion" vs "revenue
was $90.0 billion" a contradiction even when they are about different quarters:
  1. different company                        -> entity
  2. different period                         -> period
  3. different scope (consolidated, or a segment, region or other reported part such as "Greater China",
     "Devices and Consumer", "Data Center")   -> scope
  v2 only (config contradiction.contradiction_version; v1 is the official result):
  3b. terminology, if any of
     - different basis: one statement says non-GAAP, adjusted, excluding or constant currency, the other does not;
     - different name for the same metric: both name a metric of the alias table (config retrieval.facts.metrics,
       as in facts_lookup.py) and it is the same metric, worded differently ("net sales" vs "revenue"; a leading
       "total" and a plural "s" do not count), and the headline amounts differ beyond rounding (if they agree within
       rounding, the rounding rule decides);
     - renamed: either statement or its source chunk says "formerly", "renamed" or "previously reported as".
  4. headline amounts (the first money amount in each statement) differ, but
     within rounding (numbers.same_within_rounding)           -> rounding
     not within rounding, and the later filing uses recast wording -> recast
  5. otherwise a pretrained NLI cross-encoder (cross-encoder/nli-deberta-v3-small, GPU if available):
     P(contradiction) >= 0.5 -> genuine, else none.
`rules=False` skips 1-4 ("NLI alone"), to show what the rules add.

Known limitation: number extraction from table rows takes the first column, not the column of the stated period
("XBOX | 5,379 | 5,508" is read as 5,379 although the pair is about the 5,508 comparative).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable

from ..retrieval.facts_lookup import find_alias
from .numbers import parse_amounts, same_within_rounding

MODEL = "cross-encoder/nli-deberta-v3-small"
THRESHOLD = 0.5
BASIS = re.compile(r"non-gaap|\badjusted\b|\bexcluding\b|constant currency", re.I)
RENAMED = re.compile(r"\bformerly\b|\brenamed\b|previously reported as", re.I)


@dataclass
class Statement:
    text: str
    company: str
    period: str
    source: str  # accession (or "synthetic:<accession>")
    scope: str = "consolidated"


@dataclass
class Verdict:
    label: str
    probs: dict[str, float] | None  # NLI probabilities; None if a rule decided
    source_a: str
    source_b: str


class NLI:
    def __init__(self, model_name: str = MODEL, device: str | None = None):
        import torch
        from sentence_transformers import CrossEncoder
        self.model = CrossEncoder(model_name, device=device or ("cuda" if torch.cuda.is_available() else "cpu"))
        id2label = self.model.model.config.id2label
        self.labels = [id2label[i].lower() for i in range(len(id2label))]

    def probs(self, pairs: list[tuple[str, str]]) -> list[dict[str, float]]:
        scores = self.model.predict(pairs, apply_softmax=True, show_progress_bar=False)
        return [dict(zip(self.labels, map(float, s))) for s in scores]


def metric_name(text: str, aliases: list[tuple[str, str]]) -> tuple[str, str] | None:
    """(metric, wording) of the longest alias in the text; wording without a leading "total" or a plural "s"."""
    hit = find_alias(text, aliases)
    return (hit[1], re.sub(r"^total ", "", hit[0]).removesuffix("s")) if hit else None


def terminology(a: Statement, b: Statement, aliases: list[tuple[str, str]] | None = None,
                context: Callable[[Statement], str] | None = None) -> bool:
    """v2 step: different basis, different wording of the same metric, or a rename (see the module docstring)."""
    if bool(BASIS.search(a.text)) != bool(BASIS.search(b.text)):
        return True
    x, y = (metric_name(a.text, aliases), metric_name(b.text, aliases)) if aliases else (None, None)
    if x and y and x[0] == y[0] and x[1] != y[1]:
        u, v = parse_amounts(a.text)[:1], parse_amounts(b.text)[:1]
        if u and v and not same_within_rounding(*u[0], *v[0]):
            return True
    texts = [a.text, b.text] + ([context(a), context(b)] if context else [])
    return any(RENAMED.search(t) for t in texts if t)


def rule_label(a: Statement, b: Statement, recast: Callable[[str, str], bool] | None = None, version: str = "v1",
               aliases: list[tuple[str, str]] | None = None,
               context: Callable[[Statement], str] | None = None) -> str | None:
    """`aliases`: facts_lookup.alias_table(metrics); `context`: numbers.SourceText (both used by v2 only)."""
    if a.company.strip().upper() != b.company.strip().upper():
        return "entity"
    if a.period.strip().lower() != b.period.strip().lower():
        return "period"
    if a.scope.strip().lower() != b.scope.strip().lower():
        return "scope"
    if version == "v2" and terminology(a, b, aliases, context):
        return "terminology"
    x, y = parse_amounts(a.text)[:1], parse_amounts(b.text)[:1]
    if x and y and x[0][0] != y[0][0]:
        if same_within_rounding(*x[0], *y[0]):
            return "rounding"
        if recast and recast(a.source, b.source):
            return "recast"
    return None


def classify(a: Statement, b: Statement, nli: NLI, rules: bool = True,
             recast: Callable[[str, str], bool] | None = None, **v2) -> Verdict:
    """`recast(source_a, source_b)`: does the later of the two filings use recast wording (numbers.RecastCheck.later)."""
    label = rule_label(a, b, recast, **v2) if rules else None
    probs = None
    if label is None:
        probs = nli.probs([(a.text, b.text)])[0]
        label = "genuine" if probs["contradiction"] >= THRESHOLD else "none"
    return Verdict(label, probs, a.source, b.source)
