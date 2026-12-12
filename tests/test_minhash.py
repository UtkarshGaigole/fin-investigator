"""Tests for MinHash near-duplicate detection (src/investigator/dedup/minhash.py)."""
from __future__ import annotations

import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from investigator.dedup.minhash import (MinHasher, containment, detect, estimate, jaccard,  # noqa: E402
                                        lsh_candidates, shingles)
from investigator.ingestion.models import Chunk, Document  # noqa: E402
from investigator.store.metadata_store import MetadataStore  # noqa: E402

RNG = random.Random(7)
WORDS = [f"w{i}" for i in range(5000)]
H = MinHasher(128, seed=42)


def text(n: int) -> str:
    return " ".join(RNG.choice(WORDS) for _ in range(n))


def test_identical_texts_estimate_1_and_whitespace_case_do_not_matter():
    t = text(300)
    a, _ = H.signature(t)
    b, _ = H.signature("  " + t.upper().replace(" ", " \n "))
    assert estimate(a, b) == 1.0


def test_unrelated_texts_estimate_near_0():
    a, _ = H.signature(text(300))
    b, _ = H.signature(text(300))
    assert estimate(a, b) < 0.05


def test_estimate_within_0_1_of_exact_jaccard():
    base = text(400).split()
    for keep in (0.2, 0.5, 0.7, 0.9):  # pairs from unrelated to near-identical
        other = base[:int(keep * 400)] + text(400 - int(keep * 400)).split()
        exact = jaccard(shingles(" ".join(base)), shingles(" ".join(other)))
        est = estimate(H.signature(" ".join(base))[0], H.signature(" ".join(other))[0])
        assert abs(est - exact) <= 0.1, (keep, exact, est)


def test_containment_from_jaccard_and_sizes():
    a, b = set(range(100)), set(range(300))   # a inside b: J = 1/3, containment 1
    assert abs(containment(jaccard(a, b), len(a), len(b)) - 1.0) < 1e-9
    assert abs(containment(jaccard(set(range(100)), set(range(50, 150))), 100, 100) - 0.5) < 1e-9


def test_lsh_finds_a_near_duplicate_and_skips_unrelated():
    t = text(300)
    sigs = {1: H.signature(t)[0], 2: H.signature(t + " one more line")[0], 3: H.signature(text(300))[0]}
    assert lsh_candidates(sigs, {2}, 32, 4) == {(1, 2)}


def test_detect_is_incremental_and_cleaned_on_delete(tmp_path):
    store = MetadataStore(tmp_path / "t.db")
    shared, page = text(300), text(200)

    def add(name: str, body: str) -> int:
        with store.conn:
            doc_id, _ = store.add_document(Document(body, name, "html"))
            store.add_chunks([Chunk(doc_id, 0, body, 0, len(body))])
        return doc_id

    d1 = add("10k.htm", shared)
    assert detect(store, H) == {"document": 0, "chunk": 0}
    d2 = add("annual_report.pdf", shared + " " + page)   # the 10-K inside a longer PDF: containment 1
    assert detect(store, H) == {"document": 1, "chunk": 0}  # only the new document was signed and compared
    (j, c), = store.conn.execute("SELECT jaccard_estimate, containment_estimate FROM near_duplicates").fetchall()
    assert c >= 0.9 > j  # found by containment, though Jaccard is low
    signed = store.conn.execute("SELECT COUNT(*) FROM minhash_signatures").fetchone()[0]
    assert detect(store, H) == {"document": 0, "chunk": 0}  # nothing new: no work, no duplicate rows
    assert store.conn.execute("SELECT COUNT(*) FROM minhash_signatures").fetchone()[0] == signed
    with store.conn:
        store.delete_document(d2)
    assert store.conn.execute("SELECT COUNT(*) FROM near_duplicates").fetchone()[0] == 0
    assert {r[0] for r in store.conn.execute("SELECT item_id FROM minhash_signatures WHERE level = 'document'")} == {d1}
    store.close()


def test_ingest_file_runs_detection_for_the_new_document(tmp_path):
    from investigator.ingestion.pipeline import ingest_file

    store = MetadataStore(tmp_path / "t.db")
    dedup = {"num_hashes": 128, "seed": 42, "shingle_words": 5, "bands": 32, "rows": 4, "threshold": 0.8}
    r = ingest_file(store, Path(__file__).parent / "fixtures" / "sample_10k.html", {}, 20, 5, dedup)
    signed = {(lvl, i) for lvl, i in store.conn.execute("SELECT level, item_id FROM minhash_signatures")}
    chunks = {("chunk", c) for (c,) in store.conn.execute("SELECT chunk_id FROM chunks")}
    assert ("document", r.doc_id) in signed and chunks <= signed
    store.close()
