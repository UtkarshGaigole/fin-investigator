"""Incremental indexes and the demo app's upload / removal (src/investigator/demo.py)."""
from __future__ import annotations

import hashlib
import shutil
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from investigator.config import load_config  # noqa: E402
from investigator.demo import remove_uploaded, upload  # noqa: E402
from investigator.ingestion.pipeline import ingest_file  # noqa: E402
from investigator.retrieval.bm25 import BM25Index  # noqa: E402
from investigator.retrieval.dense import DenseIndex  # noqa: E402
from investigator.retrieval.facts_lookup import FactsLookup  # noqa: E402
from investigator.retrieval.router import Router  # noqa: E402
from investigator.store.metadata_store import MetadataStore  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"
TEXTS = [
    "Total revenue was 92,279 million, up 19% from the prior year.",
    "We rely on TSMC to manufacture our wafers; TSMC is a single source supplier.",
    "Gross margin increased to 43.0% driven by lower inventory charges.",
    "Export control restrictions limit sales of data center products to China.",
    "Microsoft Cloud revenue increased, and Azure revenue grew in every region.",
    "Quantum widgets revenue reached 12,345 million in the zebra segment.",
]
QUERIES = ["revenue", "TSMC wafers supplier", "quantum zebra widgets", "China export 92,279"]


class FakeDense(DenseIndex):
    """DenseIndex without the sentence-transformers model: a fixed hash vector per text."""

    def __init__(self):
        self.query_prefix = ""
        self.ids = np.zeros(0, dtype=np.int64)
        self.vecs = np.zeros((0, 8), dtype=np.float32)

    def _encode(self, texts):
        out = np.array([[b for b in hashlib.sha256(t.encode()).digest()[:8]] for t in texts], dtype=np.float32)
        return out / np.linalg.norm(out, axis=1, keepdims=True)


def bm25_state(index: BM25Index) -> tuple:
    return ({c: dict(t) for c, t in index.doc_terms.items()}, {t: dict(p) for t, p in index.postings.items()},
            dict(index.doc_len), index.total_len)


def test_bm25_add_chunks_scores_equal_full_rebuild():
    full = BM25Index()
    full.add_chunks(enumerate(TEXTS))
    grown = BM25Index()
    grown.add_chunks(enumerate(TEXTS[:3]))
    grown.add_chunks(list(enumerate(TEXTS))[3:])
    for q in QUERIES:
        assert grown.scores(q) == pytest.approx(full.scores(q))
    assert grown.total_len == full.total_len and len(grown) == len(full)


def test_bm25_remove_chunks_restores_previous_state():
    base = BM25Index()
    base.add_chunks(enumerate(TEXTS[:4]))
    before = bm25_state(base)
    scores_before = {q: base.scores(q) for q in QUERIES}
    base.add_chunks([(10, TEXTS[4]), (11, TEXTS[5])])
    assert base.search("quantum zebra")[0][0] == 11
    base.remove_chunks([10, 11])
    assert bm25_state(base) == before
    for q in QUERIES:
        assert base.scores(q) == pytest.approx(scores_before[q])


def test_dense_add_and_remove_chunks():
    d = FakeDense()
    d.add_chunks(enumerate(TEXTS[:3]))
    ids, vecs = d.ids.copy(), d.vecs.copy()
    d.add_chunks([(7, TEXTS[5])])
    assert d.search(TEXTS[5], 1)[0][0] == 7
    d.remove_chunks([7])
    assert np.array_equal(d.ids, ids) and np.array_equal(d.vecs, vecs)


def counts(store) -> dict:
    return {t: store.conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            for t in ("documents", "chunks", "facts", "entities", "relations", "minhash_signatures",
                      "near_duplicates")}


def test_upload_is_searchable_and_remove_restores_store_and_indexes(tmp_path):
    cfg = load_config()
    store = MetadataStore(tmp_path / "t.db", check_same_thread=False)
    ch = cfg["chunking"]
    ingest_file(store, FIXTURES / "sample_10k.html", {"ticker": "AAPL", "form_type": "10-K",
                                                      "period_of_report": "2025-09-27"},
                ch["chunk_words"], ch["overlap_words"], cfg["dedup"])
    rows = [tuple(r) for r in store.conn.execute("SELECT chunk_id, text FROM chunks")]
    indexes = {"bm25": BM25Index(), "dense": FakeDense()}
    for idx in indexes.values():
        idx.add_chunks(rows)
    router = Router(store, cfg["corpus"]["companies"], {"bm25": 2.0, "dense": 1.0}, {"bm25": 0.5, "dense": 1.0})
    router.facts = facts = FactsLookup(store, cfg["corpus"]["companies"], cfg["retrieval"]["facts"]["metrics"],
                                       router.company_terms)
    fact_query = "Apple revenue fiscal 2024"  # the fixture's only 10-K is fiscal_year 2024
    assert facts.lookup(fact_query) == []
    before = (counts(store), bm25_state(indexes["bm25"]), indexes["dense"].ids.copy(), len(router.doc_chunks))

    new = tmp_path / "uploads" / "zebra.txt"
    new.parent.mkdir()
    new.write_text("Item 7. Quantum widgets revenue reached 12,345 million in the zebra segment. " * 5,
                   encoding="utf-8")
    out = upload(store, new, {"ticker": "INTC", "form_type": "8-K", "period_of_report": "2026-01-01"},
                 cfg, indexes, router)
    assert out["status"] == "added" and out["n_chunks"] >= 1
    new_chunks = {r[0] for r in store.conn.execute("SELECT chunk_id FROM chunks WHERE doc_id = ?", (out["doc_id"],))}
    assert indexes["bm25"].search("quantum zebra widgets", 1)[0][0] in new_chunks
    assert router.route("Intel zebra").allowed == new_chunks  # router filters see the new document
    dup = upload(store, FIXTURES / "sample_10k.html", {}, cfg, indexes, router)
    assert dup["status"] == "exact_duplicate"  # the evaluation document is not marked as uploaded

    cf = shutil.copy(FIXTURES / "companyfacts.json", new.parent / "companyfacts.json")
    assert upload(store, Path(cf), {"ticker": "AAPL"}, cfg, indexes, router)["n_facts"] > 0
    assert [h.value for h in facts.lookup(fact_query)] == [383_285e6]  # same object, reloaded in place

    assert remove_uploaded(store, indexes, router) == {"documents": 2, "chunks": len(new_chunks)}
    assert not new.exists() and not Path(cf).exists()
    assert router.facts is facts and facts.lookup(fact_query) == []
    after = (counts(store), bm25_state(indexes["bm25"]), indexes["dense"].ids.copy(), len(router.doc_chunks))
    assert after[0] == before[0] and after[1] == before[1] and after[3] == before[3]
    assert np.array_equal(after[2], before[2])
    store.close()
