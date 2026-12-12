"""Tests for multi-step retrieval (src/investigator/retrieval/multistep.py)."""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from investigator.retrieval import multistep  # noqa: E402
from investigator.retrieval.multistep import decompose, multistep_search  # noqa: E402

TERMS = {"NVDA": ["nvda", "nvidia"], "AMD": ["amd", "advanced micro devices"], "MSFT": ["msft", "microsoft"]}


def test_two_companies_give_two_subquestions():
    assert decompose("Compare NVIDIA's and AMD's revenue", TERMS) == ["Compare NVIDIA's revenue", "Compare AMD's revenue"]


def test_two_periods_give_two_subquestions():
    assert decompose("Microsoft revenue growth Q1 FY2027 vs FY2026", TERMS) == [
        "Microsoft revenue growth Q1 FY2027", "Microsoft revenue growth FY2026"]


def test_simple_question_is_not_split():
    q = "What does Microsoft say about its cloud strategy?"
    assert decompose(q, TERMS) == [q]


def test_comparison_words_split_when_names_and_periods_do_not():
    assert decompose("How did gross margin change from the 10-K to the 10-Q?", TERMS) == [
        "How did gross margin change the 10-K?", "How did gross margin change the 10-Q?"]
    assert decompose("Is Microsoft's press release consistent with its 10-Q?", TERMS) == [
        "Is Microsoft's press release", "MSFT its 10-Q?"]  # the company goes with each side


def test_merge_interleaves_drops_duplicates_and_records_who_found_it(monkeypatch):
    lists = {"NVIDIA revenue": [1, 2, 3], "AMD revenue": [4, 1, 5]}
    monkeypatch.setattr(multistep, "routed_search",
                        lambda router, indexes, q, k, c, r: ([(cid, 1.0) for cid in lists[q]], None))
    router = SimpleNamespace(company_terms=TERMS)
    res = multistep_search(router, {}, "NVIDIA and AMD revenue", 4, 100, 60)
    assert res.subquestions == ["NVIDIA revenue", "AMD revenue"]
    assert [cid for cid, _ in res.results] == [1, 4, 2, 3]   # 1, 4, then 1 again (dropped), 2, 5... cut to 4
    assert res.found_by == {1: 0, 4: 1, 2: 0, 3: 0}
