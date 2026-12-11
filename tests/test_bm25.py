"""Tests for the from-scratch BM25 index (src/investigator/retrieval/bm25.py)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from investigator.retrieval.bm25 import BM25Index, load_or_build, tokenize  # noqa: E402
from investigator.store.metadata_store import MetadataStore  # noqa: E402

CORPUS = [
    "Total revenue was 92,279 million, up 19% from the prior year.",
    "We rely on TSMC to manufacture our wafers; TSMC is a single source supplier.",
    "The 10-K describes cybersecurity risk management and the CISO who reports to the CIO.",
    "Gross margin increased to 43.0% driven by lower inventory charges.",
    "Our 10-Q for the quarter reports revenue by segment and by geography.",
    "Export control restrictions limit sales of data center products to China.",
    "Employees: approximately 42,000 in 38 countries, most in research and development.",
    "Microsoft Cloud revenue increased, and Azure revenue grew in every region.",
]


def build(texts, **kw) -> BM25Index:
    index = BM25Index(**kw)
    for i, text in enumerate(texts):
        index.add(i, text)
    return index


def test_tokenizer_keeps_numbers_and_form_names_together():
    assert tokenize("Total revenue 92,279 in the 10-K, 10-Q and 8-K; margin 43.0%") == [
        "total", "revenue", "92,279", "in", "the", "10-k", "10-q", "and", "8-k", "margin", "43.0"]
    assert tokenize("third-party") == ["third", "party"]  # ordinary hyphenated words still split


def test_ranking_matches_rank_bm25_reference():
    rank_bm25 = pytest.importorskip("rank_bm25")
    ours = build(CORPUS, k1=1.5, b=0.75)
    ref = rank_bm25.BM25Okapi([tokenize(t) for t in CORPUS], k1=1.5, b=0.75)
    for query in ["TSMC supplier wafers", "revenue 92,279", "10-K cybersecurity CISO",
                  "revenue segment geography", "export restrictions China"]:
        ref_scores = ref.get_scores(tokenize(query))
        ours_scores = ours.scores(query)
        matched = sorted(ours_scores, key=lambda i: -ours_scores[i])
        assert matched == sorted(matched, key=lambda i: -ref_scores[i]), query


def test_incremental_add_equals_full_build_and_save_load_round_trip(tmp_path):
    full = build(CORPUS)
    grown = build(CORPUS[:5])
    for i, text in enumerate(CORPUS[5:], start=5):
        grown.add(i, text)
    grown.save(tmp_path / "bm25.json")
    loaded = BM25Index.load(tmp_path / "bm25.json")
    for query in ["revenue", "TSMC 10-K", "42,000 employees"]:
        assert loaded.scores(query) == pytest.approx(full.scores(query))
    with pytest.raises(ValueError):
        loaded.add(0, "again")


def test_load_or_build_adds_new_chunks_and_rebuilds_after_a_delete(tmp_path):
    store = MetadataStore(tmp_path / "t.db")
    with store.conn:
        store.conn.execute("INSERT INTO documents (content_hash, source_path, file_format) VALUES ('h', 'x', 'html')")
        for i, text in enumerate(CORPUS[:3]):
            store.conn.execute("INSERT INTO chunks (doc_id, chunk_index, text, char_start, char_end) "
                               "VALUES (1, ?, ?, 0, 0)", (i, text))
    path = tmp_path / "bm25.json"
    assert len(load_or_build(store, path, 1.5, 0.75)) == 3

    with store.conn:
        store.conn.execute("INSERT INTO chunks (doc_id, chunk_index, text, char_start, char_end) "
                           "VALUES (1, 3, ?, 0, 0)", (CORPUS[3],))
    index = load_or_build(store, path, 1.5, 0.75)
    assert len(index) == 4 and index.search("gross margin", 1)[0][0] == 4  # chunk_ids start at 1

    with store.conn:
        store.conn.execute("DELETE FROM chunks WHERE chunk_index = 0")
    index = load_or_build(store, path, 1.5, 0.75)
    assert sorted(index.doc_len) == [2, 3, 4]
    assert index.scores("92,279") == {}  # the deleted chunk is gone, not just hidden
    store.close()


def test_three_chunk_hand_example():
    """Worked example for the exam notes: query 'Apple revenue', k1=1.5, b=0.75."""
    index = build(["Microsoft revenue grew 19 percent",                      # A, 5 tokens
                   "Apple revenue grew 15 percent and Apple sales rose",     # B, 9 tokens
                   "NVIDIA chips use TSMC foundries"])                       # C, 5 tokens
    assert [index.doc_len[i] for i in range(3)] == [5, 9, 5]
    assert index.total_len / len(index) == pytest.approx(6.3333, abs=1e-3)
    assert index.idf("apple") == pytest.approx(0.9808, abs=1e-3)
    assert index.idf("revenue") == pytest.approx(0.4700, abs=1e-3)
    scores = index.scores("Apple revenue")
    assert scores[0] == pytest.approx(0.5192, abs=1e-3)
    assert scores[1] == pytest.approx(1.6293, abs=1e-3)
    assert 2 not in scores  # C shares no word with the query: score 0
    assert [cid for cid, _ in index.search("Apple revenue")] == [1, 0]  # B > A (> C)


def test_remove_query_stopwords_drops_them_from_the_query_only():
    index = build(["the the the the", "Apple revenue grew"], remove_query_stopwords=False)
    assert 0 in index.scores("the Apple")       # kept: 'the' scores chunk 0
    index.remove_query_stopwords = True
    assert set(index.scores("the Apple")) == {1}
    assert index.postings["the"] == {0: 4}      # the index itself still holds the stop word
