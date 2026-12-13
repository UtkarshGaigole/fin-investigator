"""XBRL number lookup: answer "metric of company in period" questions from the facts table (third method).

Parse the question:
- company: the router's company detection (config aliases + product names);
- metric:  config retrieval.facts.metrics (alias -> XBRL concepts, tried in order); the longest alias wins, so
           "gross profit" beats "profit";
- period:  "Q3 FY2027" / "third quarter of fiscal 2026", "fiscal 2026" / "FY2026" / a plain year (fiscal year),
           "July to September 2026" / "January to September 2026" (any month range), "December 2025 quarter",
           "October 25, 2026", or "latest" / "most recent". A year after Qn is the fiscal year: "Q3 2026" = Q3 of
           fiscal 2026.
Fiscal calendar: from each company's latest 10-K in the facts table (its fiscal_year and the period end most of
its facts share), so NVIDIA's year ends in late January and Microsoft's in June. Note: in the facts table
fiscal_year/fiscal_period describe the filing, not the fact (a FY2026 10-K also carries FY2024 figures), so
periods are matched by their dates: an estimated end date is snapped to a period that exists in the facts.

Lookup: all values of the concept for that exact period, newest filing first. The newest is the answer (the
current, possibly recast figure); the others are kept in FactHit.values to show recasts. The chunks returned are
those of the answer's filing whose text shows the number as filed: "115,844" for 115,844 million USD, "1.30"
for EPS, "(62)" for -62 million.
"""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

from .router import find_companies

MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                      "september", "october", "november", "december"], 1)}
MONTH = r"(january|february|march|april|may|june|july|august|september|october|november|december)"
ORDINAL = {"first": 1, "second": 2, "third": 3, "fourth": 4}
YEAR_NUM = r"'?(\d{4}|\d{2})(?![-\w])"  # not followed by "-": the "10" of "10-Q" / "10-K" is no year
YEAR = rf"(?:fy\s*|fiscal\s*(?:year\s*)?)?{YEAR_NUM}"
PERIOD_PATTERNS = [  # (kind, regex); earlier patterns win where they overlap
    ("date", re.compile(rf"\b{MONTH}\s+(\d{{1,2}}),\s*(\d{{4}})\b", re.I)),
    ("range", re.compile(rf"\b{MONTH}\s+(?:\d{{4}}\s+)?(?:to|through|-|–)\s+{MONTH}\s+(\d{{4}})\b", re.I)),
    ("month_quarter", re.compile(rf"\b{MONTH}\s+(\d{{4}})\s+quarter\b", re.I)),
    ("quarter", re.compile(rf"\bq([1-4])\s*(?:of\s+)?{YEAR}", re.I)),
    ("quarter", re.compile(rf"\b(first|second|third|fourth)[- ]quarter\s+(?:of\s+)?{YEAR}", re.I)),
    ("year", re.compile(rf"\b(?:fy\s*|fiscal\s*(?:year\s*)?){YEAR_NUM}", re.I)),
    ("year", re.compile(r"\b(20\d\d)\b")),
]
LATEST = re.compile(r"\b(?:most recent|latest|newest)\b", re.I)
SNAP_DAYS = 20      # an estimated period end may be this far from the real one (52/53-week years)
QUARTER_DAYS = (80, 100)
YEAR_DAYS = (350, 380)


def period_mentions(query: str) -> list[tuple[str, re.Match]]:
    """(kind, match) of every period named in the question, in text order; where patterns overlap the
    earlier pattern in PERIOD_PATTERNS wins ("December 2025 quarter" is one period, not also "2025")."""
    found, taken = [], []
    for kind, rx in PERIOD_PATTERNS:
        for m in rx.finditer(query):
            if not any(s < m.end() and m.start() < e for s, e in taken):
                taken.append(m.span())
                found.append((kind, m))
    return sorted(found, key=lambda x: x[1].start())


@dataclass
class Period:
    kind: str                  # "FY", "Q1".."Q4", "range", "date", "latest"
    end: date                  # estimated end; snapped to a real period at lookup
    start: date | None = None  # estimated start (ranges only)
    text: str = ""


@dataclass
class FactHit:
    ticker: str
    metric: str
    concept: str
    value: float
    unit: str
    start: str | None
    end: str
    accession: str
    filed: str
    form: str
    chunk_ids: list[int] = field(default_factory=list)
    values: list[tuple] = field(default_factory=list)  # (value, accession, filed, form), newest filing first

    def describe(self) -> str:
        span = f"{self.start}..{self.end}" if self.start else self.end
        recast = f"; other values {[v for v, *_ in self.values if v != self.value]}" if any(
            v != self.value for v, *_ in self.values) else ""
        return (f"{self.ticker} {self.metric} {span} = {self.value:,.2f} {self.unit} ({self.concept}, "
                f"{self.accession}, {len(self.chunk_ids)} chunks){recast}")


def _shift_years(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year + years)
    except ValueError:  # 29 February
        return d.replace(year=d.year + years, day=28)


def _month_end(year: int, month: int) -> date:
    return (date(year + month // 12, month % 12 + 1, 1)) - timedelta(days=1)


def _year(text: str) -> int:
    return int(text) + 2000 if len(text) == 2 else int(text)


def text_forms(value: float, unit: str) -> list[str]:
    """How a value appears in the filing's text: USD and shares in millions, per-share amounts with 2 decimals."""
    if "/" in unit:  # USD/shares
        return [f"{abs(value):.2f}"]
    millions = value / 1e6
    if abs(millions - round(millions)) > 1e-6:
        return [f"{abs(millions):,.1f}"]
    n = f"{abs(round(millions)):,}"
    return [f"({n})", f"-{n}"] if value < 0 else [n]


def alias_table(metrics: dict[str, dict]) -> list[tuple[str, str]]:
    """(alias, metric name), longest alias first, so "gross profit" beats "profit"."""
    return sorted(((a.lower(), name) for name, m in metrics.items() for a in m["aliases"]), key=lambda x: -len(x[0]))


def find_alias(text: str, aliases: list[tuple[str, str]]) -> tuple[str, str] | None:
    """The longest alias in the text as (alias, metric name), or None."""
    lower = text.lower()
    return next(((alias, name) for alias, name in aliases
                 if re.search(rf"(?<![\w-]){re.escape(alias)}(?![\w-])", lower)), None)


class FactsLookup:
    def __init__(self, store, companies: list[dict], metrics: dict[str, dict], company_terms: dict[str, list[str]]):
        self._args = (store, companies, metrics, company_terms)
        self.conn = store.conn
        self.cik = {co["ticker"]: int(co["cik"]) for co in companies}
        self.company_terms = company_terms
        self.metrics = metrics
        self.aliases = alias_table(metrics)
        concepts = sorted({c for m in metrics.values() for c in m["concepts"]})
        self.facts: dict[tuple[int, str], list[dict]] = defaultdict(list)
        self.durations: dict[int, set[tuple[date, date]]] = defaultdict(set)
        cols = "cik, concept, unit, value, period_start, period_end, accession, filed, form"
        for row in self.conn.execute(f"SELECT {cols} FROM facts WHERE taxonomy = 'us-gaap' AND concept IN "
                                     f"({','.join('?' * len(concepts))})", concepts):
            f = dict(zip([c.strip() for c in cols.split(",")], row))
            self.facts[(f["cik"], f["concept"])].append(f)
            if f["period_start"]:
                self.durations[f["cik"]].add((date.fromisoformat(f["period_start"]), date.fromisoformat(f["period_end"])))
        self.fy_anchor = {cik: self._anchor(cik) for cik in self.cik.values()}

    def reload(self) -> None:
        """Re-read the facts table after uploads or removals. In place: the retriever and the verifier share this object."""
        self.__init__(*self._args)

    def _anchor(self, cik: int) -> tuple[int, date] | None:
        """(fiscal_year, year end) of the company's latest 10-K: the latest end of its full-year facts
        (the 10-K also carries earlier years as comparatives, all with the same fiscal_year)."""
        row = self.conn.execute(
            "SELECT fiscal_year, MAX(period_end) FROM facts WHERE cik = ? AND fiscal_period = 'FY' "
            "AND form IN ('10-K', '10-K/A') AND period_start IS NOT NULL "
            "AND julianday(period_end) - julianday(period_start) BETWEEN ? AND ? "
            "GROUP BY accession ORDER BY MAX(filed) DESC LIMIT 1", (cik, *YEAR_DAYS)).fetchone()
        return (row[0], date.fromisoformat(row[1])) if row else None

    # ---- parsing ----
    def metric(self, query: str) -> str | None:
        hit = find_alias(query, self.aliases)
        return hit[1] if hit else None

    def periods(self, query: str, ticker: str) -> list[Period]:
        anchor = self.fy_anchor.get(self.cik[ticker])
        found = [(m.start(), p) for kind, m in period_mentions(query) if (p := self._period(kind, m, anchor))]
        if not found and LATEST.search(query):
            found.append((0, Period("latest", date.max, text="latest")))
        return [p for _, p in sorted(found, key=lambda x: x[0])]

    def fiscal_year_end(self, ticker: str, fiscal_year: int) -> date | None:
        anchor = self.fy_anchor.get(self.cik[ticker])
        return _shift_years(anchor[1], fiscal_year - anchor[0]) if anchor else None

    def _period(self, kind: str, m: re.Match, anchor) -> Period | None:
        g = [x.lower() if x else x for x in m.groups()]
        if kind == "date":
            try:
                return Period("date", date(int(g[2]), MONTHS[g[0]], int(g[1])), text=m.group(0))
            except ValueError:  # no such day, e.g. "February 30, 2026"
                return None
        if kind == "range":
            year = int(g[2])
            start_year = year - 1 if MONTHS[g[0]] > MONTHS[g[1]] else year
            return Period("range", _month_end(year, MONTHS[g[1]]), date(start_year, MONTHS[g[0]], 1), m.group(0))
        if kind == "month_quarter":
            return Period("Q", _month_end(int(g[1]), MONTHS[g[0]]), text=m.group(0))
        if not anchor:
            return None
        if kind == "quarter":
            q = ORDINAL.get(g[0]) or int(g[0])
            prev_end = _shift_years(anchor[1], _year(g[1]) - 1 - anchor[0])
            return Period(f"Q{q}", prev_end + timedelta(days=round(q * 91.3)), text=m.group(0))
        return Period("FY", _shift_years(anchor[1], _year(g[0]) - anchor[0]), text=m.group(0))

    def parse(self, query: str) -> tuple[list[str], str | None, dict[str, list[Period]]]:
        """(companies, metric, periods per company); the router uses facts only if all three are found."""
        tickers = [t for t in find_companies(query, self.company_terms) if t in self.cik]
        return tickers, self.metric(query), {t: self.periods(query, t) for t in tickers}

    # ---- lookup ----
    def _snap(self, cik: int, p: Period, instant: bool) -> tuple[date | None, date] | None:
        """The real (start, end) of the period; start None for balance-sheet (instant) values."""
        if p.kind == "date" and instant:
            return None, p.end
        spans = self.durations[cik]
        if p.kind == "range":
            fits = [s for s in spans if abs((s[0] - p.start).days) <= SNAP_DAYS and abs((s[1] - p.end).days) <= SNAP_DAYS]
        else:
            lo, hi = YEAR_DAYS if p.kind == "FY" else QUARTER_DAYS
            fits = [s for s in spans if lo <= (s[1] - s[0]).days <= hi]
            if p.kind == "latest":
                fits = [max(fits, key=lambda s: s[1])] if fits else []
            else:
                limit = 3 if p.kind == "date" else SNAP_DAYS
                fits = [s for s in fits if abs((s[1] - p.end).days) <= limit]
        if not fits:
            return None
        best = min(fits, key=lambda s: abs((s[1] - p.end).days) if p.kind != "latest" else 0)
        return (None if instant else best[0]), best[1]

    def lookup(self, query: str) -> list[FactHit]:
        tickers, metric, periods = self.parse(query)
        if not metric:
            return []
        hits = []
        for ticker in tickers:
            cik = self.cik[ticker]
            for p in periods[ticker]:
                for concept in self.metrics[metric]["concepts"]:
                    rows = self.facts.get((cik, concept), [])
                    if not rows:
                        continue
                    instant = not any(r["period_start"] for r in rows)
                    span = self._snap(cik, p, instant)
                    if not span:
                        continue
                    start, end = (d.isoformat() if d else None for d in span)
                    match = sorted((r for r in rows if r["period_end"] == end and r["period_start"] == start),
                                   key=lambda r: (r["filed"], r["accession"]), reverse=True)
                    if not match:
                        continue
                    top = match[0]
                    hit = FactHit(ticker, metric, concept, top["value"], top["unit"], start, end, top["accession"],
                                  top["filed"], top["form"],
                                  values=[(r["value"], r["accession"], r["filed"], r["form"]) for r in match])
                    hit.chunk_ids = self._chunks_with_value(hit, match)
                    hits.append(hit)
                    break
        return hits

    def _chunks_with_value(self, hit: FactHit, match: list[dict]) -> list[int]:
        """Chunks of the answer's filing that show the number; else of another filing with the same value."""
        forms = text_forms(hit.value, hit.unit)
        rx = re.compile("|".join(rf"(?<![\d.,]){re.escape(f)}(?![\d]|,\d|\.\d)" for f in forms))
        accessions = [hit.accession] + [r["accession"] for r in match if r["value"] == hit.value]
        for acc in dict.fromkeys(accessions):
            ids = [cid for cid, text in self.conn.execute(
                "SELECT c.chunk_id, c.text FROM chunks c JOIN documents d USING (doc_id) "
                "WHERE d.accession = ? AND d.file_format != 'xbrl_json' ORDER BY c.chunk_id", (acc,))
                   if rx.search(text)]
            if ids:
                return ids
        return []

    def search(self, query: str, k: int = 10, allowed: set[int] | None = None) -> list[tuple[int, float]]:
        """Same interface as the BM25 and dense indexes: (chunk_id, score), best first.
        A chunk that also names the metric scores 2, otherwise 1."""
        scored: dict[int, float] = {}
        for hit in self.lookup(query):
            aliases = [a for a, name in self.aliases if name == hit.metric]
            for cid in hit.chunk_ids:
                if allowed is not None and cid not in allowed:
                    continue
                (text,) = self.conn.execute("SELECT text FROM chunks WHERE chunk_id = ?", (cid,)).fetchone()
                score = 2.0 if any(a in text.lower() for a in aliases) else 1.0
                scored[cid] = max(scored.get(cid, 0.0), score)
        return sorted(scored.items(), key=lambda x: (-x[1], x[0]))[:k]
