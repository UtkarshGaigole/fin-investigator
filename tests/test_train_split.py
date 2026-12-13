"""Training data for the question-type classifier stays separate from the evaluation set (train/)."""
from __future__ import annotations

import re
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "train"))

from check_leakage import find_leaks, shared_run  # noqa: E402
from investigator.store.metadata_store import MetadataStore  # noqa: E402
from sample_passages import eval_evidence_chunks, is_boilerplate, sample  # noqa: E402
from sample_for_review import agreement, make_sample  # noqa: E402

FILLER = " ".join(f"word{i}" for i in range(60))  # long enough not to count as boilerplate
DOCS = [  # (ticker, form_type, accession)
    ("AMD", "10-K", "0000002488-26-000018"),
    ("AMD", "10-Q", "0000002488-26-000191"),   # other filing of the same company: lenient match
    ("NVDA", "10-K", "0001045810-26-000021"),
    ("NVDA", "8-K", "0001045810-26-000088"),
]
CHUNKS = [  # (doc_id, text); chunk_id = position + 1
    (1, "We rely on TSMC for all wafers. " + FILLER),           # 1: gold quote, listed filing (strict)
    (2, "Again: we rely on TSMC for all wafers. " + FILLER),    # 2: same quote, other AMD filing (lenient)
    (2, "AMD quarterly text about something else. " + FILLER),  # 3: free
    (3, "NVIDIA text judged relevant by hand. " + FILLER),      # 4: judged yes
    (3, "NVIDIA text judged not relevant. " + FILLER),          # 5: judged no -> stays free
    (4, "Forward-looking statements ... forward-looking statements " + FILLER),  # 6: boilerplate
    (4, "NVIDIA press release body. " + FILLER),                # 7: free
    (1, "too short"),                                           # 8: boilerplate (short)
]


def make_store(tmp_path):
    store = MetadataStore(tmp_path / "t.db")
    with store.conn:
        for i, (ticker, form, acc) in enumerate(DOCS, start=1):
            store.conn.execute("INSERT INTO documents (content_hash, source_path, file_format, ticker, form_type, "
                               "accession) VALUES (?, 'x', 'html', ?, ?, ?)", (f"h{i}", ticker, form, acc))
        for i, (doc_id, text) in enumerate(CHUNKS):
            store.conn.execute("INSERT INTO chunks (doc_id, chunk_index, text, char_start, char_end) "
                               "VALUES (?, ?, ?, 0, 0)", (doc_id, i, text))
    queries = tmp_path / "queries.csv"
    queries.write_text("id,query,query_type,companies,gold_answer,gold_evidence\n"
                       "q1,Who makes AMD wafers?,relational,AMD,TSMC,0000002488-26-000018|Item 1A|rely on TSMC\n",
                       encoding="utf-8")
    judgments = tmp_path / "judgments.csv"
    judgments.write_text("query_id,chunk_id,accession_or_file,relevant,quote,reason,judged_by,verified\n"
                         "q1,4,0001045810-26-000021,yes,,x,x,yes\nq1,5,0001045810-26-000021,no,,x,x,yes\n",
                         encoding="utf-8")
    return store, queries, judgments


def test_excluded_chunks_never_appear_in_the_sample(tmp_path):
    store, queries, judgments = make_store(tmp_path)
    excluded = eval_evidence_chunks(store, queries, judgments)
    assert excluded == {1, 2, 4}  # strict + lenient gold quote, and the chunk judged yes
    picked, skipped = sample(store, excluded, n=100)  # ask for more than exist: everything allowed is taken
    ids = {p["chunk_id"] for p in picked}
    assert not ids & excluded
    assert ids == {3, 5, 7}  # boilerplate (6, 8) skipped too
    assert skipped == {"eval_evidence": 3, "boilerplate": 2}
    assert {p["doc_type"] for p in picked if p["chunk_id"] == 7} == {"press release"}
    store.close()


def test_sample_is_reproducible_and_spread_over_strata(tmp_path):
    store, queries, judgments = make_store(tmp_path)
    first, _ = sample(store, set(), n=3, seed=42)
    again, _ = sample(store, set(), n=3, seed=42)
    assert first == again
    assert len({(p["ticker"], p["doc_type"]) for p in first}) == 3  # round-robin: 3 different strata
    store.close()


def test_boilerplate_detection():
    assert is_boilerplate("This release contains forward-looking statements. Forward-looking statements are ... "
                          + FILLER)
    assert is_boilerplate("Item 1 Item 1A Item 1B Item 1C Item 2 Item 3 " + FILLER)  # table of contents
    assert not is_boilerplate("24 Table of Contents Overview: revenue grew in every segment. " + FILLER)


def bag_of_words(texts: list[str]) -> np.ndarray:
    """Stand-in encoder: word counts, L2-normalised. Word order does not matter, so a reworded copy stays close."""
    vocab = sorted({w for t in texts for w in re.findall(r"[a-z0-9']+", t.lower())} | {"<pad>"})
    pos = {w: i for i, w in enumerate(vocab)}
    vecs = np.zeros((len(texts), len(vocab)))
    for i, t in enumerate(texts):
        for w in re.findall(r"[a-z0-9']+", t.lower()):
            vecs[i, pos[w]] += 1
    return vecs / np.linalg.norm(vecs, axis=1, keepdims=True)


EVAL = ["What was NVIDIA's revenue in its most recent quarter?",
        "Which of the five companies name TSMC as a supplier or manufacturing partner?"]


def test_leak_check_removes_planted_near_copies():
    def encode(texts):  # one shared vocabulary for training and eval questions
        vecs = bag_of_words(texts + EVAL + TRAIN)
        return vecs[:len(texts)]

    TRAIN = [
        "What was NVIDIA's revenue, most recent quarter, in its filings?",  # reworded, no 5-word run: cosine rule
        "Which of the five companies name Samsung as a chip supplier?",      # shares "which of the five companies"
        "How does Intel describe waste reduction in its factories?",         # unrelated: kept
    ]
    results = find_leaks(TRAIN, EVAL, encode)
    assert "cosine" in results[0]["reason"] and results[0]["eval_index"] == 0
    assert "shares 5 words" in results[1]["reason"] and results[1]["eval_index"] == 1
    assert results[2]["reason"] == ""


def test_shared_run_ignores_case_and_punctuation():
    assert shared_run("WHICH of the five, companies?", "which of the five companies name") == "which of the five companies"
    assert shared_run("which of the five firms", "which of the five companies") is None


def test_leak_check_with_the_real_model():
    pytest.importorskip("sentence_transformers")
    from check_leakage import bge_encoder

    try:
        encoder = bge_encoder("cpu")
    except OSError as e:  # model not downloaded and no network
        pytest.skip(f"bge-small not available offline: {e}")
    results = find_leaks(["What was NVIDIA's revenue in the most recent quarter?",
                          "How does Intel describe waste reduction in its factories?"], EVAL, encoder)
    assert results[0]["reason"] and results[0]["eval_index"] == 0  # one word changed: removed
    assert results[1]["reason"] == "" and results[1]["cosine"] < 0.85


def test_review_sample_hides_labels_and_agreement():
    rows = [{"train_id": f"t{t}{i}", "question": f"q {t} {i}", "query_type": t}
            for t in ["exact", "semantic", "temporal", "relational", "multi_hop", "contradiction", "unanswerable"]
            for i in range(12)]
    picked = make_sample(rows)
    assert len(picked) == 70 and set(picked[0]) == {"train_id", "question", "my_label"}
    assert make_sample(rows) == picked  # fixed seed
    assert agreement([("exact", "exact"), ("semantic", "semantic")]) == (1.0, 1.0)
    observed, kappa = agreement([("exact", "exact"), ("exact", "semantic"), ("semantic", "semantic"),
                                 ("semantic", "exact")])
    assert observed == 0.5 and kappa == pytest.approx(0.0)
