"""Tests for the document-type classifier (src/investigator/classify/doc_type.py)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from investigator.classify.doc_type import (DocTypeClassifier, label_from_metadata,  # noqa: E402
                                            leave_one_company_out, majority_vote)
from investigator.ingestion.pipeline import ingest_file  # noqa: E402
from investigator.store.metadata_store import MetadataStore  # noqa: E402


def test_majority_vote_and_ties():
    assert majority_vote(["10-Q", "10-K", "10-Q"]) == "10-Q"
    assert majority_vote(["10-K", "annual report"], {"10-K": 0.6, "annual report": 1.2}) == "annual report"
    assert majority_vote(["annual report", "10-K"]) == "10-K"  # tie without probabilities: first in CLASSES


def test_leave_one_company_out_never_shares_a_document_or_company():
    rows = [{"ticker": t, "doc_id": d} for t, d, n in [("AAPL", 1, 3), ("AAPL", 2, 2), ("MSFT", 3, 4),
                                                         ("NVDA", 4, 1)] for _ in range(n)]
    folds = list(leave_one_company_out(rows))
    assert [t for t, _, _ in folds] == ["AAPL", "MSFT", "NVDA"]
    for ticker, train, test in folds:
        assert {r["doc_id"] for r in train}.isdisjoint({r["doc_id"] for r in test})
        assert {r["ticker"] for r in test} == {ticker} and ticker not in {r["ticker"] for r in train}
        assert len(train) + len(test) == len(rows)


def test_labels_from_metadata():
    assert label_from_metadata("10-K", "10-K") == "10-K"
    assert label_from_metadata("8-K", "8-K EX-99.1 press release") == "press release"
    assert label_from_metadata("10-K/A", "10-K/A") == "other"
    assert label_from_metadata("annual report PDF", "8-K Item 8.01 recast of FY2026 10-K") == "other"
    assert label_from_metadata("annual report PDF", "10-K as filed (PDF copy from investor site)") == "10-K"
    assert label_from_metadata("annual report PDF", "annual report") == "annual report"
    assert label_from_metadata(None, None) is None  # no metadata: not a training example


def test_ingestion_fills_doc_class_without_metadata(tmp_path):
    model = DocTypeClassifier().fit(
        ["annual report on form 10-k fiscal year risk factors"] * 3 + ["press release quarterly results ceo said"] * 3,
        ["10-K"] * 3 + ["press release"] * 3)
    model.save(tmp_path / "m.pkl")
    store = MetadataStore(tmp_path / "t.db")
    r = ingest_file(store, Path(__file__).parent / "fixtures" / "sample_10k.html", {}, 20, 5,
                    doc_classifier=DocTypeClassifier.load(tmp_path / "m.pkl"))
    (doc_class,) = store.conn.execute("SELECT doc_class FROM documents WHERE doc_id = ?", (r.doc_id,)).fetchone()
    assert doc_class in ("10-K", "press release")
    assert DocTypeClassifier.load(tmp_path / "missing.pkl") is None
    store.close()
