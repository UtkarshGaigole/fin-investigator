"""Rule-based query router: method weights, company filter and date filter from the question text.

Rules (each one is printed in Route.reasons, so every decision can be checked):
- exact terms  -> BM25 gets the higher weight: quoted text, 'Item 1C' / 'Note 16', form names (10-K),
                  figures (92,279 / 60%), and acronyms like TSMC or GAAP; otherwise dense leads.
- company      -> config aliases + tickers; filter to those companies. "which companies" / "five companies"
                  means all of them: no filter.
- date         -> "most recent" / "latest" / "newest": newest 10-Q (if the question says quarter), 10-K (annual, year,
                  10-K) or either, per company; that report and everything filed for a later period is kept
                  (so the press release for the same quarter stays in).
                  A year: period_of_report in that year; "fiscal 2026" / "FY2026" also allows 2025, since a
                  fiscal year can end early in the calendar year (NVIDIA: January) or in the year before.
"""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field

from .fusion import rrf

QUOTED = re.compile(r"(?<![a-z])'[^']{3,}'(?![a-z])|\"[^\"]{3,}\"", re.I)  # the ' in NVIDIA's is no quote
ITEM_NOTE = re.compile(r"\b(?:item|note)\s+\d+[a-z]?\b", re.I)
FORM = re.compile(r"\b\d{1,2}-[kq]\b", re.I)
FIGURE = re.compile(r"\b\d{1,3}(?:,\d{3})+\b|\b\d+(?:\.\d+)?\s?%")
ACRONYM = re.compile(r"\b[A-Z]{3,}\b")
LATEST = re.compile(r"\b(?:most recent|latest|newest)\b", re.I)  # not "current": non-current assets
ALL_COMPANIES = re.compile(r"\b(?:which (?:of the \w+ )?compan(?:y|ies)|all (?:five )?companies|five companies)\b", re.I)
YEAR = re.compile(r"\b(?:(fy|fiscal(?: year)?)\s*)?(20\d\d)\b", re.I)


@dataclass
class Route:
    weights: dict[str, float]
    tickers: list[str] | None = None        # company filter (None = all companies)
    years: set[int] | None = None           # period_of_report years allowed
    latest_from: dict[str, str] | None = None  # ticker -> newest report period kept from (most recent)
    allowed: set[int] | None = None         # chunk_ids that pass both filters (None = no filter)
    reasons: list[str] = field(default_factory=list)

    def describe(self) -> str:
        w = " ".join(f"{m}={v:g}" for m, v in self.weights.items())
        date = (f"from {self.latest_from}" if self.latest_from else
                f"years {sorted(self.years)}" if self.years else "-")
        return f"{w} | companies {','.join(self.tickers) if self.tickers else 'all'} | date {date}"


class Router:
    def __init__(self, store, companies: list[dict], exact_weights: dict, default_weights: dict):
        self.exact_weights, self.default_weights = exact_weights, default_weights
        self.aliases = {co["ticker"]: [co["ticker"].lower(), *(a.lower() for a in co.get("aliases", []))]
                        for co in companies}
        self.docs = [dict(r) for r in store.conn.execute(
            "SELECT doc_id, ticker, form_type, period_of_report FROM documents WHERE file_format != 'xbrl_json'")]
        self.doc_chunks: dict[int, list[int]] = defaultdict(list)
        for chunk_id, doc_id in store.conn.execute("SELECT chunk_id, doc_id FROM chunks"):
            self.doc_chunks[doc_id].append(chunk_id)

    def route(self, query: str) -> Route:
        r = Route(weights=dict(self.default_weights))
        exact = [m.group(0) for rx in (QUOTED, ITEM_NOTE, FORM, FIGURE) for m in rx.finditer(query)]
        names = {n for ns in self.aliases.values() for n in ns}
        exact += [w for w in ACRONYM.findall(query) if w.lower() not in names]  # NVIDIA / AMD name a company
        if exact:
            r.weights = dict(self.exact_weights)
            r.reasons.append(f"exact terms {exact}")

        lower = query.lower()
        named = [t for t, names in self.aliases.items()
                 if any(re.search(rf"\b{re.escape(n)}\b", lower) for n in names)]
        if named and not ALL_COMPANIES.search(query):
            r.tickers = named
            r.reasons.append(f"companies {named}")

        if LATEST.search(query):
            forms = (["10-Q"] if "quarter" in lower else
                     ["10-K"] if re.search(r"\b(?:annual|year|10-k)\b", lower) else ["10-K", "10-Q"])
            r.latest_from = {}
            for ticker in r.tickers or list(self.aliases):
                periods = [d["period_of_report"] for d in self.docs
                           if d["ticker"] == ticker and d["form_type"] in forms and d["period_of_report"]]
                if periods:
                    r.latest_from[ticker] = max(periods)
            r.reasons.append(f"most recent {'/'.join(forms)}")
        else:
            years: set[int] = set()
            for fiscal, year in YEAR.findall(query):
                years |= {int(year) - 1, int(year)} if fiscal else {int(year)}
            if years:
                r.years = years
                r.reasons.append(f"years {sorted(years)}")

        if r.tickers or r.years or r.latest_from is not None:
            r.allowed = {c for d in self.docs if self._keep(d, r) for c in self.doc_chunks[d["doc_id"]]}
        return r

    @staticmethod
    def _keep(doc: dict, r: Route) -> bool:
        if r.tickers and doc["ticker"] not in r.tickers:
            return False
        period = doc["period_of_report"] or ""
        if r.latest_from is not None:
            return doc["ticker"] in r.latest_from and period >= r.latest_from[doc["ticker"]]
        if r.years:
            return period[:4].isdigit() and int(period[:4]) in r.years
        return True


def routed_search(router: Router, indexes: dict, query: str, k: int, candidates: int, rrf_k: int):
    """Route the question, search each weighted method inside the filters, fuse with weighted RRF."""
    r = router.route(query)
    methods = [m for m, w in r.weights.items() if w > 0]
    lists = [[cid for cid, _ in indexes[m].search(query, candidates, r.allowed)] for m in methods]
    return rrf(lists, rrf_k, [r.weights[m] for m in methods])[:k], r
