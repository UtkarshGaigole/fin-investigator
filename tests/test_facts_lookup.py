"""Tests for the XBRL number lookup (src/investigator/retrieval/facts_lookup.py), on a small synthetic store."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from investigator.retrieval.facts_lookup import FactsLookup, period_mentions, text_forms  # noqa: E402
from investigator.retrieval.router import Router  # noqa: E402
from investigator.store.metadata_store import MetadataStore  # noqa: E402

COMPANIES = [{"ticker": "NVDA", "cik": 1045810, "aliases": ["nvidia"]},
             {"ticker": "MSFT", "cik": 789019, "aliases": ["microsoft"]}]
METRICS = {"revenue": {"aliases": ["revenue", "net sales"],
                       "concepts": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax"]},
           "gross profit": {"aliases": ["gross profit"], "concepts": ["GrossProfit"]}}
NV_10K, NV_10Q, NV_OLD, MS_10K = "0001045810-26-000021", "0001045810-26-000101", "0001045810-26-000099", "0001193125-26-323660"
FACTS = [  # cik, concept, value, start, end, fiscal_year, fiscal_period, form, accession, filed
    # NVIDIA: fiscal year ends late January; its FY2026 10-K also carries FY2025 (fiscal_year says 2026 for both).
    (1045810, "Revenues", 215_938e6, "2025-01-27", "2026-01-25", 2026, "FY", "10-K", NV_10K, "2026-02-25"),
    (1045810, "Revenues", 130_497e6, "2024-01-29", "2025-01-26", 2026, "FY", "10-K", NV_10K, "2026-02-25"),
    (1045810, "Revenues", 115_844e6, "2026-07-27", "2026-10-25", 2027, "Q3", "10-Q", NV_10Q, "2026-11-19"),
    (1045810, "Revenues", 293_681e6, "2026-01-26", "2026-10-25", 2027, "Q3", "10-Q", NV_10Q, "2026-11-19"),
    (1045810, "Revenues", 115_000e6, "2026-07-27", "2026-10-25", 2027, "Q3", "8-K", NV_OLD, "2026-11-18"),  # earlier
    # Microsoft: fiscal year ends 30 June.
    (789019, "RevenueFromContractWithCustomerExcludingAssessedTax", 331_839e6, "2025-07-01", "2026-06-30", 2026, "FY",
     "10-K", MS_10K, "2026-07-29"),
    (789019, "RevenueFromContractWithCustomerExcludingAssessedTax", 281_724e6, "2024-07-01", "2025-06-30", 2026, "FY",
     "10-K", MS_10K, "2026-07-29"),
]
CHUNKS = [  # accession, text
    (NV_10Q, "Revenue $ 115,844 $ 57,006 $ 293,681"),        # 1: the number, with the metric word
    (NV_10Q, "Data Center compute grew; total of 115,844."),  # 2: the number only
    (NV_10Q, "Revenue was 1,115,844 thousand in another unit"),  # 3: not the number (part of a longer one)
    (MS_10K, "Total revenue 331,839 281,724"),               # 4
]


@pytest.fixture
def lookup(tmp_path):
    store = MetadataStore(tmp_path / "t.db")
    with store.conn:
        store.conn.execute("INSERT INTO documents (content_hash, source_path, file_format) VALUES ('x', 'x', 'xbrl_json')")
        docs = {}
        for acc in (NV_10Q, MS_10K):
            cur = store.conn.execute("INSERT INTO documents (content_hash, source_path, file_format, accession) "
                                     "VALUES (?, ?, 'html', ?)", (acc, acc, acc))
            docs[acc] = cur.lastrowid
        for i, (acc, text) in enumerate(CHUNKS):
            store.conn.execute("INSERT INTO chunks (doc_id, chunk_index, text, char_start, char_end) "
                               "VALUES (?, ?, ?, 0, 0)", (docs[acc], i, text))
        for cik, concept, value, start, end, fy, fp, form, acc, filed in FACTS:
            store.conn.execute(
                "INSERT INTO facts (doc_id, cik, taxonomy, concept, unit, value, period_start, period_end, "
                "fiscal_year, fiscal_period, form, accession, filed) VALUES (1, ?, 'us-gaap', ?, 'USD', ?, ?, ?, ?, ?, "
                "?, ?, ?)", (cik, concept, value, start, end, fy, fp, form, acc, filed))
    terms = {"NVDA": ["nvda", "nvidia", "geforce"], "MSFT": ["msft", "microsoft"]}
    yield FactsLookup(store, COMPANIES, METRICS, terms), store
    store.close()


def test_nvidia_revenue_q3_fy2027_finds_115844_million_in_the_10q(lookup):
    facts, _ = lookup
    [hit] = facts.lookup("NVIDIA revenue Q3 FY2027")
    assert (hit.value, hit.unit, hit.concept) == (115_844e6, "USD", "Revenues")
    assert (hit.start, hit.end, hit.accession) == ("2026-07-27", "2026-10-25", NV_10Q)  # the quarter, not 9 months
    assert hit.chunk_ids == [1, 2]                         # chunk 3 has 1,115,844: not the number
    assert [v for v, *_ in hit.values] == [115_844e6, 115_000e6]  # newest filing first; the older value is kept
    assert facts.search("NVIDIA revenue Q3 FY2027", 10) == [(1, 2.0), (2, 1.0)]  # chunk naming the metric first
    assert facts.search("NVIDIA revenue Q3 FY2027", 10, allowed={2}) == [(2, 1.0)]
    assert facts.lookup("GeForce maker's revenue Q3 FY2027")[0].value == 115_844e6  # product name -> company


def test_question_without_metric_returns_nothing(lookup):
    facts, _ = lookup
    assert facts.lookup("What did NVIDIA say about AI in Q3 FY2027?") == []
    assert facts.search("What did NVIDIA say about AI in Q3 FY2027?", 10) == []


def test_fiscal_year_maps_to_each_companys_own_dates(lookup):
    facts, _ = lookup
    [nv] = facts.lookup("NVIDIA revenue in fiscal 2026")
    assert (nv.start, nv.end, nv.value) == ("2025-01-27", "2026-01-25", 215_938e6)  # year ends late January
    [ms] = facts.lookup("Microsoft revenue FY2026")
    assert (ms.start, ms.end, ms.value) == ("2025-07-01", "2026-06-30", 331_839e6)  # year ends in June
    [ms25] = facts.lookup("Microsoft revenue fiscal 2025")
    assert (ms25.start, ms25.end) == ("2024-07-01", "2025-06-30")  # an earlier year, from the comparatives
    assert facts.lookup("Microsoft revenue fiscal 2030") == []  # no such period: nothing, not a guess


def test_router_adds_facts_with_weight_2_only_with_company_metric_and_period(lookup):
    facts, store = lookup
    router = Router(store, COMPANIES, {"bm25": 2.0, "dense": 1.0}, {"bm25": 0.5, "dense": 1.0},
                    version="fixed", facts=facts, facts_weight=2.0)
    assert router.route("NVIDIA revenue Q3 FY2027").weights["facts"] == 2.0
    for question in ["NVIDIA revenue", "Revenue in Q3 FY2027", "What did NVIDIA say about AI in Q3 FY2027?"]:
        assert "facts" not in router.route(question).weights  # weight 0: left out


def test_text_forms_match_the_filing_layout():
    assert text_forms(115_844e6, "USD") == ["115,844"]
    assert text_forms(-62e6, "USD") == ["(62)", "-62"]
    assert text_forms(1.3, "USD/shares") == ["1.30"]


def test_period_patterns_and_form_names_are_not_years():
    found = lambda q: [(kind, m.group(0)) for kind, m in period_mentions(q)]  # noqa: E731
    assert found("NVIDIA's Q3 10-Q revenue") == []           # "10" of 10-Q is no two-digit year
    assert found("Apple Q4 10-K net income, FY 10-K") == []
    assert found("Revenue in Q3 FY27 and fiscal 2026") == [("quarter", "Q3 FY27"), ("year", "fiscal 2026")]
    assert found("R&D for January to September 2026 vs the December 2025 quarter") == [
        ("range", "January to September 2026"), ("month_quarter", "December 2025 quarter")]
    assert found("Receivables on October 25, 2026") == [("date", "October 25, 2026")]


def test_impossible_date_is_no_period(lookup):
    facts, _ = lookup
    q = "What was NVIDIA's revenue on February 30, 2026?"
    assert facts.periods(q, "NVDA") == []
    assert facts.lookup(q) == []
