"""Multi-step retrieval (requirement D), minimal rule-based version: decompose, search each part, merge.

Decomposition rules, in this order:
1. companies: two or more companies named (the router's detection, product names included) -> one
   sub-question per company, the other companies' names removed;
2. periods: two or more periods named (facts_lookup.period_mentions) -> one sub-question per period, the other
   periods removed. Rules 1 and 2 combine: 2 companies x 2 periods = 4 sub-questions.
3. comparison words, only if rules 1-2 did not split: "from X to Y" and "changed between X and Y" -> X and Y
   each in place of the phrase; "compare X with/and/to Y" -> X and Y; "faster than", "than", "consistent with"
   -> the text before and after the word, each prefixed with the companies the question names.
No rule fires -> one sub-question: the question itself (the router's result, unchanged).

Each sub-question is searched with the router (including the facts lookup). The ranked lists are interleaved
(sub-question 1 rank 1, sub-question 2 rank 1, sub-question 1 rank 2, ...), duplicates dropped, cut to k.
found_by records which sub-question found each chunk (for display and for D5, evidence per sub-question).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from itertools import product

from .facts_lookup import period_mentions
from .router import find_companies, routed_search

END = r"(?=[,?.;]|$)"
COMPARISONS = [  # (regex, kind): "replace" puts each side in place of the phrase; "sides" keeps the text around it
    (re.compile(rf"\bfrom\s+(.+?)\s+to\s+(.+?){END}", re.I), "replace"),
    (re.compile(rf"\bchanged\s+between\s+(.+?)\s+and\s+(.+?){END}", re.I), "replace"),
    (re.compile(rf"\bcompare\s+(.+?)\s+(?:with|and|to|against)\s+(.+?){END}", re.I), "replace"),
    (re.compile(r"\b(?:faster than|consistent with|than)\b", re.I), "sides"),
]


@dataclass
class MultiStepResult:
    subquestions: list[str]
    results: list[tuple[int, float]]                       # (chunk_id, score), best first
    found_by: dict[int, int] = field(default_factory=dict)  # chunk_id -> index of the sub-question


JOINER_BEFORE = re.compile(r"(?:,|\band|\bor|\bvs\.?|\bversus|\bcompared\s+(?:with|to))\s*$", re.I)
JOINER_AFTER = re.compile(r"^\s*(?:,|and\b|or\b|vs\.?|versus\b|compared\s+(?:with|to)\b)", re.I)


def _tidy(text: str) -> str:
    text = re.sub(r"\s+([?.,;])", r"\1", text)
    return re.sub(r"\s{2,}", " ", text).strip(" ,;")


def _without(query: str, spans: list[tuple[int, int]]) -> str:
    """The question with these parts removed, each with the joining word next to it
    ("A and B" without B -> "A"; without A -> "B")."""
    for start, end in sorted(spans, reverse=True):
        before = JOINER_BEFORE.search(query[:start])
        after = JOINER_AFTER.search(query[end:])
        if before:
            start = before.start()
        elif after:
            end += after.end()
        query = query[:start] + query[end:]
    return _tidy(query)


def _company_spans(query: str, company_terms: dict[str, list[str]], keep: str) -> list[tuple[int, int]]:
    """Where the other companies are named (a possessive 's goes with the name)."""
    return [m.span() for t, names in company_terms.items() if t != keep for n in names
            for m in re.finditer(rf"\b{re.escape(n)}(?:'s)?\b", query, re.I)]


def decompose(query: str, company_terms: dict[str, list[str]]) -> list[str]:
    companies = find_companies(query, company_terms)
    periods = [m.span() for _, m in period_mentions(query)]
    by_company = [_company_spans(query, company_terms, t) for t in companies] if len(companies) > 1 else [[]]
    by_period = [[s for s in periods if s != keep] for keep in periods] if len(periods) > 1 else [[]]
    if len(by_company) > 1 or len(by_period) > 1:
        subs = [_without(query, c + p) for c, p in product(by_company, by_period)]
        return list(dict.fromkeys(subs))
    for rx, kind in COMPARISONS:
        m = rx.search(query)
        if not m:
            continue
        if kind == "replace":
            subs = [_tidy(query[:m.start()] + side + query[m.end():]) for side in m.groups()]
        else:
            prefix = " ".join(n for n in companies)
            left, right = _tidy(query[:m.start()]), _tidy(query[m.end():])
            if not left or not right:
                continue
            subs = [left, right if not companies or find_companies(right, company_terms) else f"{prefix} {right}"]
        return list(dict.fromkeys(s for s in subs if s))
    return [query]


def multistep_search(router, indexes: dict, query: str, k: int, candidates: int, rrf_k: int) -> MultiStepResult:
    subs = decompose(query, router.company_terms)
    if len(subs) == 1:
        results, _ = routed_search(router, indexes, query, k, candidates, rrf_k)
        return MultiStepResult(subs, results, {cid: 0 for cid, _ in results})
    ranked = [[cid for cid, _ in routed_search(router, indexes, s, k, candidates, rrf_k)[0]] for s in subs]
    merged, found_by = [], {}
    for rank in range(k):
        for i, lst in enumerate(ranked):
            if rank < len(lst) and lst[rank] not in found_by:
                found_by[lst[rank]] = i
                merged.append(lst[rank])
    merged = merged[:k]
    return MultiStepResult(subs, [(cid, 1 / (n + 1)) for n, cid in enumerate(merged)],
                           {cid: found_by[cid] for cid in merged})
