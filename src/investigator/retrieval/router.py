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

Versions (config retrieval.router.version): "frozen" = the rules as of ADR-009, kept unchanged so the official
result can be reproduced. "fixed" = three post-hoc fixes for bugs found on question set 2:
- the form a question names wins for "latest" ("latest 10-K" -> newest 10-K), and "quarter" must be a word
  (it matched "headquartered", q26);
- a named company stays the filter even with "which companies" ("Which companies does NVIDIA name...", q38);
- product names map to their company (config retrieval.router.products; "iPhone" -> AAPL, q41).
Optional facts (FactsLookup): the XBRL number lookup joins as a third method with facts_weight when the
question names a company, a metric and a period; otherwise it is left out (weight 0).
Optional classify(question) -> question type replaces the exact-terms rule for the weights: type "exact" gets
exact_weights, every other type default_weights (the same split the rule makes).
"""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Callable

from .fusion import fused_search

QUOTED = re.compile(r"(?<![a-z])'[^']{3,}'(?![a-z])|\"[^\"]{3,}\"", re.I)  # the ' in NVIDIA's is no quote
ITEM_NOTE = re.compile(r"\b(?:item|note)\s+\d+[a-z]?\b", re.I)
FORM = re.compile(r"\b\d{1,2}-[kq]\b", re.I)
FIGURE = re.compile(r"\b\d{1,3}(?:,\d{3})+\b|\b\d+(?:\.\d+)?\s?%")
ACRONYM = re.compile(r"\b[A-Z]{3,}\b")
LATEST = re.compile(r"\b(?:most recent|latest|newest)\b", re.I)  # not "current": non-current assets
ALL_COMPANIES = re.compile(r"\b(?:which (?:of the \w+ )?compan(?:y|ies)|all (?:five )?companies|five companies)\b", re.I)
ALL_FIVE = re.compile(r"\b(?:all (?:five )?companies|five companies)\b", re.I)  # fixed: "which companies" no longer
QUARTER = re.compile(r"\bquarter(?:s|ly)?\b", re.I)
YEAR = re.compile(r"\b(?:(fy|fiscal(?: year)?)\s*)?(20\d\d)\b", re.I)


def find_companies(query: str, company_terms: dict[str, list[str]]) -> list[str]:
    """Tickers whose name, alias or product name appears in the question as a whole word."""
    lower = query.lower()
    return [t for t, names in company_terms.items() if any(re.search(rf"\b{re.escape(n)}\b", lower) for n in names)]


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
        why = "; ".join(self.reasons) or "no rule fired"
        return f"{w} | companies {','.join(self.tickers) if self.tickers else 'all'} | date {date} | why: {why}"


class Router:
    def __init__(self, store, companies: list[dict], exact_weights: dict, default_weights: dict,
                 version: str = "frozen", products: dict[str, list[str]] | None = None,
                 classify: Callable[[str], str] | None = None, classifier_name: str = "classifier",
                 facts=None, facts_weight: float = 2.0):
        if version not in ("frozen", "fixed"):
            raise ValueError(f"router version must be 'frozen' or 'fixed', not {version!r}")
        self.exact_weights, self.default_weights = exact_weights, default_weights
        self.version, self.classify, self.classifier_name = version, classify, classifier_name
        self.facts, self.facts_weight = facts, facts_weight
        self.aliases = {co["ticker"]: [co["ticker"].lower(), *(a.lower() for a in co.get("aliases", []))]
                        for co in companies}
        # Names that point to a company; only company names (not products) are kept out of the acronym rule.
        self.company_terms = {t: list(ns) for t, ns in self.aliases.items()}
        if version == "fixed":
            for ticker, names in (products or {}).items():
                self.company_terms.setdefault(ticker, []).extend(n.lower() for n in names)
        self.refresh(store)

    def refresh(self, store) -> None:
        """Re-read the documents and chunks the filters use (after documents were added or removed)."""
        self.docs = [dict(r) for r in store.conn.execute(
            "SELECT doc_id, ticker, form_type, period_of_report FROM documents WHERE file_format != 'xbrl_json'")]
        self.doc_chunks: dict[int, list[int]] = defaultdict(list)
        for chunk_id, doc_id in store.conn.execute("SELECT chunk_id, doc_id FROM chunks"):
            self.doc_chunks[doc_id].append(chunk_id)
        if self.facts:
            self.facts.reload()

    def route(self, query: str) -> Route:
        r = Route(weights=dict(self.default_weights))
        exact = [m.group(0) for rx in (QUOTED, ITEM_NOTE, FORM, FIGURE) for m in rx.finditer(query)]
        names = {n for ns in self.aliases.values() for n in ns}
        exact += [w for w in ACRONYM.findall(query) if w.lower() not in names]  # NVIDIA / AMD name a company
        if self.classify:
            qtype = self.classify(query)
            r.weights = dict(self.exact_weights if qtype == "exact" else self.default_weights)
            r.reasons.append(f"type {qtype} ({self.classifier_name})")
        elif exact:
            r.weights = dict(self.exact_weights)
            r.reasons.append(f"exact terms {exact}")

        if self.facts:
            tickers, metric, periods = self.facts.parse(query)
            found = [p.text for ps in periods.values() for p in ps]
            if tickers and metric and found:
                r.weights["facts"] = self.facts_weight
                r.reasons.append(f"facts {metric} {tickers} {sorted(set(found))}")

        lower = query.lower()
        named = find_companies(query, self.company_terms)
        no_filter = (ALL_FIVE if self.version == "fixed" else ALL_COMPANIES).search(query)
        if named and not no_filter:
            r.tickers = named
            r.reasons.append(f"companies {named}")

        if LATEST.search(query):
            if self.version == "fixed":
                named_forms = {m.group(0).upper() for m in FORM.finditer(query)}
                forms = (sorted(named_forms) if named_forms else ["10-Q"] if QUARTER.search(query) else
                         ["10-K"] if re.search(r"\b(?:annual|year)\b", lower) else ["10-K", "10-Q"])
            else:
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
    return fused_search({m: indexes[m] for m in r.weights}, query, k, candidates, rrf_k, r.weights, r.allowed), r


def build_router(store, cfg: dict, version: str | None = None, classifier: str | None = None,
                 facts: bool = False) -> Router:
    """The router as config.yaml sets it (retrieval.router.router_version and .classifier); arguments override.
    facts=True adds the XBRL number lookup (router.facts) with retrieval.router.facts_weight."""
    from ..classify.query_type import load_classifier  # here, not at the top: facts_lookup imports this module
    from .facts_lookup import FactsLookup

    rc = cfg["retrieval"]["router"]
    version, classifier = version or rc["router_version"], classifier or rc["classifier"]
    router = Router(store, cfg["corpus"]["companies"], rc["exact_weights"], rc["default_weights"],
                    version=version, products=rc.get("products"), classifier_name=classifier,
                    classify=load_classifier(classifier, cfg["paths"]["query_types"], cfg["paths"]["query_type_model"]),
                    facts_weight=rc["facts_weight"])
    if facts:
        router.facts = FactsLookup(store, cfg["corpus"]["companies"], cfg["retrieval"]["facts"]["metrics"],
                                   router.company_terms)
    return router
