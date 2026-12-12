"""Contradiction detection, layer 1: numbers in the XBRL facts table (requirement E).

For a company + metric + period (parsed by FactsLookup: the same metric alias table and fiscal calendars as the
number lookup) collect every value reported for it, across all filings and all of the metric's concepts, and
label each pair of differing values. Rules, first match wins:

  entity       different companies
  period       different periods (start/end dates)
  terminology  different XBRL concepts for the same metric (e.g. Revenues vs RevenueFromContractWithCustomer...)
  rounding     |a - b| <= 0.5% of the larger, or equal after rounding both to the coarser shown precision
               ($92.3 billion has precision $0.1 billion; 92,279 in a table in millions has precision $1 million)
  recast       the later filing's text says "recast", "reclassified" or "conform to the current period's
               presentation"
  genuine      none of the above: two filings report different numbers for the same thing

Each distinct value is kept once, with the first filing that reported it; equal values agree ("none") and
are not returned. Every pair carries both values with their filing (accession, filing date, form) as evidence.

No scope rule here: the facts table holds only consolidated (dimension-free) us-gaap values; segment and region
figures are compared in layer 2 (nli.py, scope label).

Known gap: a stock split changes per-share values; filings that do not say "recast" then show as genuine (NVIDIA
EPS, 10-for-1 split in 2024).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from itertools import combinations

LABELS = ("none", "period", "entity", "scope", "terminology", "rounding", "recast", "genuine")
RECAST_WORDS = re.compile(r"\brecast\b|\breclassified\b|conform to the current period'?s presentation", re.I)
ROUNDING_SHARE = 0.005
SCALE = {"thousand": 1e3, "million": 1e6, "billion": 1e9, "trillion": 1e12}
# A money amount: "$92.3 billion", "$3,320", "92,279" (table cell), "$(11,441)". A bare number needs "$", a
# thousands comma or a scale word, so years ("2026"), percentages and counts ("up 12 percent") are skipped.
AMOUNT = re.compile(r"(\$\s?\(?\s?)?(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?(?!\d|\.\d|,\d|\s?%|\s?percent)"
                    r"(?:\s?(thousand|million|billion|trillion)\b)?", re.I)


@dataclass
class Reported:
    """One value as one filing reports it."""
    ticker: str
    concept: str
    start: str | None
    end: str
    value: float
    precision: float
    accession: str
    filed: str
    form: str


@dataclass
class NumberPair:
    label: str
    a: Reported  # the older filing
    b: Reported  # the newer filing


def parse_amounts(text: str) -> list[tuple[float, float]]:
    """Money amounts in reading order as (value in USD, precision in USD).

    shortcut: a number without a scale word is read as millions (how the filings' tables are shown); upgrade by
    reading the table's "(In millions)" header when statements from thousand-scale tables appear."""
    out = []
    for m in AMOUNT.finditer(text):
        dollar, whole, frac, scale = m.groups()
        if not (dollar or scale or "," in whole):
            continue
        mult = SCALE[scale.lower()] if scale else 1e6
        decimals = len(frac) - 1 if frac else 0
        sign = -1 if dollar and "(" in dollar else 1
        out.append((sign * float(whole.replace(",", "") + (frac or "")) * mult, mult / 10 ** decimals))
    return out


def same_within_rounding(a: float, pa: float, b: float, pb: float) -> bool:
    """True if a and b can be the same number shown at different precisions."""
    if abs(a - b) <= ROUNDING_SHARE * max(abs(a), abs(b)):
        return True
    p = max(pa, pb)
    return round(a / p) == round(b / p)


def classify(a: Reported, b: Reported, recast: bool) -> str:
    """Label one pair; `recast` says whether the newer filing's text uses recast wording."""
    if a.ticker != b.ticker:
        return "entity"
    if (a.start, a.end) != (b.start, b.end):
        return "period"
    if a.value == b.value:
        return "none"
    if a.concept != b.concept:
        return "terminology"
    if same_within_rounding(a.value, a.precision, b.value, b.precision):
        return "rounding"
    return "recast" if recast else "genuine"


class RecastCheck:
    """Does a filing's text use recast wording? One query per accession, cached."""

    def __init__(self, conn):
        self.conn, self.cache = conn, {}

    def __call__(self, accession: str) -> bool:
        if accession not in self.cache:
            self.cache[accession] = any(RECAST_WORDS.search(text) for (text,) in self.conn.execute(
                "SELECT c.text FROM chunks c JOIN documents d USING (doc_id) WHERE d.accession = ?", (accession,)))
        return self.cache[accession]

    def later(self, acc_a: str, acc_b: str) -> bool:
        """Recast wording in the later of two filings (by filing date); False if either is unknown."""
        dates = dict(self.conn.execute("SELECT accession, MAX(filing_date) FROM documents WHERE accession IN (?, ?) "
                                       "GROUP BY accession", (acc_a, acc_b)))
        if acc_a == acc_b or len(dates) < 2:
            return False
        return self(max((acc_a, acc_b), key=lambda acc: (dates[acc], acc)))


class SourceText:
    """Text of the chunk of a statement's filing that contains its quote ("" if none). One query per statement, cached."""

    def __init__(self, conn):
        self.conn, self.cache = conn, {}

    def __call__(self, statement) -> str:
        key = (statement.text, statement.source)
        if key not in self.cache:
            quote = " ".join(statement.text.split())
            self.cache[key] = next((text for (text,) in self.conn.execute(
                "SELECT c.text FROM chunks c JOIN documents d USING (doc_id) WHERE d.accession = ?", (statement.source,))
                if quote in " ".join(text.split())), "")
        return self.cache[key]


def collect(lookup, query: str) -> list[Reported]:
    """Every distinct value of the question's metric for its companies and periods, across filings and concepts."""
    tickers, metric, periods = lookup.parse(query)
    if not metric:
        return []
    found = {}
    for ticker in tickers:
        cik = lookup.cik[ticker]
        for p in periods[ticker]:
            for concept in lookup.metrics[metric]["concepts"]:
                rows = lookup.facts.get((cik, concept), [])
                instant = not any(r["period_start"] for r in rows)
                span = lookup._snap(cik, p, instant) if rows else None
                if not span:
                    continue
                start, end = (d.isoformat() if d else None for d in span)
                for r in rows:
                    if (r["period_start"], r["period_end"]) == (start, end):
                        rep = Reported(ticker, concept, start, end, r["value"], 1e6 if r["unit"] == "USD" else 0.01,
                                       r["accession"], r["filed"], r["form"])
                        found.setdefault((ticker, concept, start, end, rep.value), []).append(rep)
    # each distinct value once, with the first filing that reported it as evidence
    return sorted((min(reps, key=lambda r: (r.filed, r.accession)) for reps in found.values()),
                  key=lambda r: (r.filed, r.accession))


def compare(lookup, query: str, recast: RecastCheck) -> list[NumberPair]:
    """Labelled pairs of differing values for a "metric of company in period" question (equal values dropped)."""
    pairs = []
    for a, b in combinations(collect(lookup, query), 2):  # sorted, so b is the newer filing
        label = classify(a, b, recast(b.accession) if a.accession != b.accession else False)
        if label != "none":
            pairs.append(NumberPair(label, a, b))
    return pairs
