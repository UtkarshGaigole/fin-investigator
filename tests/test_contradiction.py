"""Tests for contradiction detection (src/investigator/contradiction/)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from investigator.contradiction.nli import NLI, Statement, rule_label  # noqa: E402
from investigator.contradiction.numbers import RecastCheck, Reported, classify, parse_amounts  # noqa: E402
from investigator.ingestion.models import Chunk, Document  # noqa: E402
from investigator.store.metadata_store import MetadataStore  # noqa: E402
from investigator.retrieval.facts_lookup import alias_table  # noqa: E402


def rep(value, precision=1e6, end="2026-09-30", ticker="MSFT", concept="Revenues", accession="a"):
    return Reported(ticker, concept, "2026-07-01", end, value, precision, accession, "2026-10-28", "10-Q")


def test_amounts_and_rounding_rule():
    assert parse_amounts("Revenue was $92.3 billion and increased 19% in fiscal 2026") == [(92.3e9, 1e8)]
    assert parse_amounts("Total revenue | 92,279 | 77,673")[0] == (92279e6, 1e6)
    assert parse_amounts("$( 11,441 )")[0][0] == -11441e6
    # 92.3 billion vs 92,279 million: rounding, in the facts layer and in the text layer
    assert classify(rep(92.3e9, 1e8), rep(92279e6), recast=False) == "rounding"
    a = Statement("Revenue was $92.3 billion and increased 19%", "MSFT", "Q1 FY2027", "x")
    b = Statement("Total revenue | 92,279 | 77,673", "MSFT", "Q1 FY2027", "y")
    assert rule_label(a, b) == "rounding"


def test_rule_order():
    assert classify(rep(90.0e9), rep(92.3e9, end="2026-06-30"), recast=True) == "period"
    assert classify(rep(90.0e9), rep(92.3e9, ticker="NVDA"), recast=True) == "entity"
    assert classify(rep(90.0e9), rep(92.3e9, concept="RevenueFromContract"), recast=True) == "terminology"
    assert classify(rep(90.0e9), rep(90.0e9, accession="b"), recast=True) == "none"
    assert classify(rep(29433e6), rep(34153e6), recast=True) == "recast"
    assert classify(rep(29433e6), rep(34153e6), recast=False) == "genuine"
    a = Statement("Revenue was $92.3 billion", "MSFT", "Q1 FY2027", "x")
    assert rule_label(a, Statement("Revenue was $90.0 billion", "MSFT", "Q4 FY2026", "y")) == "period"
    assert rule_label(a, Statement("Revenue was $90.0 billion", "NVDA", "Q1 FY2027", "y")) == "entity"
    assert rule_label(a, Statement("Revenue was $90.0 billion", "MSFT", "Q1 FY2027", "y")) is None  # -> NLI


def test_segment_vs_consolidated_is_scope():
    total = Statement("Total net sales | $478,834 | 15% | $416,161", "AAPL", "FY2026", "x")  # scope: consolidated
    china = Statement("Greater China | 82,378 | 28% | 64,377", "AAPL", "FY2026", "x", "Greater China")
    assert rule_label(china, total) == "scope"
    assert rule_label(china, Statement(total.text, "AAPL", "FY2025", "y")) == "period"  # period before scope
    assert rule_label(china, Statement(total.text, "MSFT", "FY2026", "y")) == "entity"


def test_recast_wording_is_read_from_the_later_filing(tmp_path):
    store = MetadataStore(tmp_path / "t.db")
    for acc, date, body in (("old", "2025-07-30", "Depreciation 34,153"),
                            ("new", "2026-07-29", "We have recast certain prior period amounts. Depreciation 29,433")):
        doc_id, _ = store.add_document(Document(body, acc, "html", {"accession": acc, "filing_date": date}))
        store.add_chunks([Chunk(doc_id, 0, body, 0, len(body))])
    check = RecastCheck(store.conn)
    assert check.later("old", "new") and check.later("new", "old")
    assert not check.later("old", "old") and not check.later("old", "synthetic:old")
    store.close()


def test_nli_model_returns_three_probabilities():
    try:
        nli = NLI()
    except OSError as e:  # model not downloaded and no network
        pytest.skip(f"NLI model not available: {e}")
    [p] = nli.probs([("Revenue was $92.3 billion.", "Revenue was $81.0 billion.")])
    assert set(p) == {"contradiction", "entailment", "neutral"}
    assert abs(sum(p.values()) - 1) < 1e-4 and p["contradiction"] > 0.5


def test_review_sheet_round_trip():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    from apply_contradiction_review import apply, parse_review
    from make_contradiction_review import search_words
    assert search_words("Total revenue | 92,279 | 77,673") == "Total revenue 92,279"
    assert search_words("Net recognized losses (gains) on investments | ( 11,047) | 5,329") == \
        "Net recognized losses (gains) on investments 11,047"
    assert len(search_words("Data Center revenue was $51.2 billion, up 66% from a year ago").split()) == 7
    sheet = ("Tick `- [x] checked` when right.\n## c01 — gold label: period   (real)\n- [x] checked\n"
             "## c02 — gold label: terminology   (real)\nCorrect label: scope\n- [X] checked\n"
             "## c03 — gold label: none   (real)\nCorrect label: wrong\n- [ ] checked\n")
    review = parse_review(sheet)
    assert review == {"c01": (True, None), "c02": (True, "scope"), "c03": (False, "wrong")}
    rows = [{"pair_id": f"c0{i}", "gold_label": g, "synthetic": "no", "verified": "no"}
            for i, g in ((1, "period"), (2, "terminology"), (3, "none"))]
    checked, changed, problems = apply(rows, review)
    assert (checked, changed) == (2, 1) and len(problems) == 1
    assert [(r["gold_label"], r["verified"]) for r in rows] == [("period", "yes"), ("scope", "yes"), ("none", "no")]
    assert all(r["synthetic"] == "no" for r in rows)  # only verified and gold_label are written


def test_add_new_keeps_existing_sections_verbatim():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    from make_contradiction_review import existing_sections
    sheet = "# head\n\n## c01 — gold label: period   (real)\nnote\n- [x] checked\n\n## c02 — gold label: none   (real)\n- [ ] checked\n"
    old = existing_sections(sheet)
    assert list(old) == ["c01", "c02"] and "- [x] checked" in old["c01"] and "c02" not in old["c01"]


ALIASES = alias_table({"revenue": {"aliases": ["revenue", "revenues", "net sales", "total net sales", "total revenue"]},
                       "net income": {"aliases": ["net income"]}})


def v2(a, b, context=None):
    return rule_label(a, b, version="v2", aliases=ALIASES, context=context)


def test_terminology_different_basis():
    gaap = Statement("Net income was $36.6 billion and increased 32% on a GAAP basis", "MSFT", "Q1 FY2027", "x")
    non = Statement("was $36.4 billion and increased 18% (up 19% in constant currency) on a non-GAAP basis",
                    "MSFT", "Q1 FY2027", "x")
    assert v2(gaap, non) == "terminology"
    assert rule_label(gaap, non) is None  # v1 (default) unchanged: goes to NLI


def test_terminology_same_metric_different_name():
    pr = Statement("The Company posted quarterly revenue of $109.4 billion", "AAPL", "Q3 FY2026", "x")
    tq = Statement("Total net sales | 109,417 | 94,036", "AAPL", "Q3 FY2026", "y")
    assert v2(pr, tq) == "rounding"  # names differ, but the values agree within rounding: rounding decides
    other = Statement("Total net sales | 94,036 | 85,777", "AAPL", "Q3 FY2026", "y")
    assert v2(pr, other) == "terminology"  # names differ and values differ beyond rounding
    # "Total revenue" vs "Revenue" is the same wording: not terminology, so rounding still applies
    assert v2(Statement("Revenue was $92.3 billion", "MSFT", "Q1 FY2027", "x"),
              Statement("Total revenue | 92,279 | 77,673", "MSFT", "Q1 FY2027", "y")) == "rounding"


def test_terminology_renamed_in_text_or_source_chunk():
    a = Statement("Segment A | 5,508 | 5,621", "MSFT", "Q1 FY2026", "x")
    b = Statement("Segment B | 5,508 | 5,379", "MSFT", "Q1 FY2026", "y")
    assert v2(a, b) is None
    assert v2(a, b, context=lambda s: "Segment B (formerly Segment A)" if s is b else "") == "terminology"
    assert v2(a, Statement("Segment B, previously reported as Segment A, | 5,508", "MSFT", "Q1 FY2026", "y")) == "terminology"
