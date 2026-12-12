"""Contradiction detection, layer 2: two text statements (requirement E).

Rules first, because an NLI model only sees the two sentences and calls "revenue was $92.3 billion" vs "revenue
was $90.0 billion" a contradiction even when they are about different quarters:
  1. different company                        -> entity
  2. different period                         -> period
  3. different scope (consolidated, or a segment, region or other reported part such as "Greater China",
     "Devices and Consumer", "Data Center")   -> scope
  4. headline amounts (the first money amount in each statement) differ, but
     within rounding (numbers.same_within_rounding)           -> rounding
     not within rounding, and the later filing uses recast wording -> recast
  5. otherwise a pretrained NLI cross-encoder (cross-encoder/nli-deberta-v3-small, GPU if available):
     P(contradiction) >= 0.5 -> genuine, else none.
`rules=False` skips 1-4 ("NLI alone"), to show what the rules add.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from .numbers import parse_amounts, same_within_rounding

MODEL = "cross-encoder/nli-deberta-v3-small"
THRESHOLD = 0.5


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


def rule_label(a: Statement, b: Statement, recast: Callable[[str, str], bool] | None = None) -> str | None:
    if a.company.strip().upper() != b.company.strip().upper():
        return "entity"
    if a.period.strip().lower() != b.period.strip().lower():
        return "period"
    if a.scope.strip().lower() != b.scope.strip().lower():
        return "scope"
    x, y = parse_amounts(a.text)[:1], parse_amounts(b.text)[:1]
    if x and y and x[0][0] != y[0][0]:
        if same_within_rounding(*x[0], *y[0]):
            return "rounding"
        if recast and recast(a.source, b.source):
            return "recast"
    return None


def classify(a: Statement, b: Statement, nli: NLI, rules: bool = True,
             recast: Callable[[str, str], bool] | None = None) -> Verdict:
    """`recast(source_a, source_b)`: does the later of the two filings use recast wording (numbers.RecastCheck.later)."""
    label = rule_label(a, b, recast) if rules else None
    probs = None
    if label is None:
        probs = nli.probs([(a.text, b.text)])[0]
        label = "genuine" if probs["contradiction"] >= THRESHOLD else "none"
    return Verdict(label, probs, a.source, b.source)
