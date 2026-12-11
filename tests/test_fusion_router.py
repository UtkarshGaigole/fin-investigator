"""Tests for RRF fusion and the rule-based router."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from investigator.retrieval.fusion import rrf  # noqa: E402
from investigator.retrieval.router import Router  # noqa: E402
from investigator.store.metadata_store import MetadataStore  # noqa: E402


def test_rrf_hand_example():
    # BM25 ranks 1,2,3 ; dense ranks 3,1,2. Hand: 1 -> 1/61 + 1/62 = 0.03252, 3 -> 1/63 + 1/61 = 0.03227,
    # 2 -> 1/62 + 1/63 = 0.03200. So 1 > 3 > 2.
    fused = rrf([[1, 2, 3], [3, 1, 2]], k=60)
    assert [d for d, _ in fused] == [1, 3, 2]
    assert fused[0][1] == pytest.approx(1 / 61 + 1 / 62)


def test_rrf_any_number_of_lists_weights_and_missing_ids():
    assert [d for d, _ in rrf([[1], [2], [2]])] == [2, 1]               # three lists
    assert [d for d, _ in rrf([[1], [2]], weights=[1.0, 2.0])] == [2, 1]  # weight beats a tie
    assert dict(rrf([[1, 2], [2]], k=60))[1] == pytest.approx(1 / 61)    # absent from a list: adds nothing
    with pytest.raises(ValueError):
        rrf([[1], [2]], weights=[1.0])


COMPANIES = [{"ticker": "NVDA", "aliases": ["nvidia"]}, {"ticker": "AAPL", "aliases": ["apple"]}]
DOCS = [  # ticker, form, period_of_report
    ("NVDA", "10-K", "2026-01-25"), ("NVDA", "10-Q", "2026-07-26"), ("NVDA", "10-Q", "2026-10-25"),
    ("NVDA", "8-K", "2026-11-17"), ("AAPL", "10-K", "2026-09-26"),
]


@pytest.fixture
def router(tmp_path):
    store = MetadataStore(tmp_path / "t.db")
    with store.conn:
        for i, (ticker, form, period) in enumerate(DOCS, start=1):
            store.conn.execute("INSERT INTO documents (content_hash, source_path, file_format, ticker, form_type, "
                               "period_of_report) VALUES (?, 'x', 'html', ?, ?, ?)", (f"h{i}", ticker, form, period))
            store.conn.execute("INSERT INTO chunks (doc_id, chunk_index, text, char_start, char_end) "
                               "VALUES (?, 0, 'text', 0, 0)", (i,))  # chunk_id == doc_id here
    yield Router(store, COMPANIES, {"bm25": 2.0, "dense": 1.0}, {"bm25": 0.5, "dense": 1.0})
    store.close()


def test_router_most_recent_quarter_keeps_newest_10q_and_later_press_release(router):
    r = router.route("What was NVIDIA's revenue in its most recent quarter?")
    assert r.tickers == ["NVDA"] and r.weights == {"bm25": 0.5, "dense": 1.0}
    assert r.allowed == {3, 4}  # the 10-Q for 2026-10-25 and the 8-K after it


def test_router_exact_terms_fiscal_year_and_no_filter(router):
    r = router.route("According to NVIDIA's fiscal 2026 10-K 'Human Capital Management' section, how many employees?")
    assert r.weights["bm25"] == 2.0 and r.years == {2025, 2026}
    assert r.allowed == {1, 2, 3, 4}
    r = router.route("Which of the five companies name TSMC as a supplier?")
    assert r.tickers is None and r.allowed is None and r.weights["bm25"] == 2.0  # TSMC is an exact term
    r = router.route("Is Apple's 'Other non-current assets' the same?")
    assert r.latest_from is None  # 'non-current' is not 'current'
    assert router.route("What was Apple's revenue in fiscal 2030?").allowed == set()  # nothing to find


BM25_LIST = ["X", "Y", *(f"b{i}" for i in range(3, 15)), "Z"]   # Z at rank 15
DENSE_LIST = ["Z", *(f"d{i}" for i in range(2, 8)), "X"]          # X at rank 8, Y absent


def test_rrf_three_chunk_example_x_z_y():
    fused = rrf([BM25_LIST, DENSE_LIST], k=60)
    scores, pos = dict(fused), {d: i for i, (d, _) in enumerate(fused)}
    assert scores["X"] == pytest.approx(0.031099, abs=1e-6)  # 1/61 + 1/68
    assert scores["Z"] == pytest.approx(0.029727, abs=1e-6)  # 1/75 + 1/61
    assert scores["Y"] == pytest.approx(0.016129, abs=1e-6)  # 1/62, not in the dense list
    assert pos["X"] < pos["Z"] < pos["Y"]  # Y ties with d2 for 3rd, so only the relative order is checked


def test_rrf_ties_break_the_same_way_every_time():
    fused = rrf([BM25_LIST, DENSE_LIST], k=60)
    assert dict(fused)["Y"] == dict(fused)["d2"]          # exact tie: both 1/62
    ids = [d for d, _ in fused]
    assert ids.index("Y") < ids.index("d2")               # lower id first ("Y" < "d2"), as in BM25
    assert rrf([DENSE_LIST, BM25_LIST], k=60) == fused    # list order does not matter
    assert all(rrf([BM25_LIST, DENSE_LIST], k=60) == fused for _ in range(5))
