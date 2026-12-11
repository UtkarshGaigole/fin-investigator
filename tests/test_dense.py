"""Tests for dense retrieval (src/investigator/retrieval/dense.py). Uses the real bge-small model."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
pytest.importorskip("sentence_transformers")

from investigator.retrieval.dense import DenseIndex, load_or_build  # noqa: E402
from investigator.store.metadata_store import MetadataStore  # noqa: E402

MODEL = "BAAI/bge-small-en-v1.5"
PREFIX = "Represent this sentence for searching relevant passages: "
CHUNKS = [
    "We rely on third-party wafer foundries to manufacture our chips.",
    "Total revenue increased 19% to $92.3 billion.",
    "Our data centers are powered by renewable energy.",
    "Export controls restrict sales of advanced GPUs to China.",
    "The CISO reports to the Chief Information Officer.",
]


@pytest.fixture(scope="module")
def index():
    try:
        return DenseIndex(MODEL, PREFIX)
    except OSError as e:  # first run with no internet: the model cannot be downloaded
        pytest.skip(f"{MODEL} not available offline: {e}")


def test_paraphrase_is_closer_than_unrelated(index):
    near = index.similarity("outside chip manufacturers", "third-party wafer foundries")
    far = index.similarity("outside chip manufacturers", "renewable energy")
    assert near > far


def test_query_gets_prefix_and_chunks_do_not(index):
    query = "Who makes the chips?"
    assert np.allclose(index.encode_query(query), index._encode([PREFIX + query])[0])
    index.ids, index.vecs = index.ids[:0], index.vecs[:0]
    index.add([7], [CHUNKS[0]])
    assert np.allclose(index.vecs[0], index._encode([CHUNKS[0]])[0])  # stored without the prefix
    assert abs(float(np.linalg.norm(index.vecs[0])) - 1) < 1e-4       # normalised: cosine = dot


def test_incremental_add_equals_full_build_and_survives_reload(index, tmp_path):
    store = MetadataStore(tmp_path / "t.db")
    with store.conn:
        store.conn.execute("INSERT INTO documents (content_hash, source_path, file_format) VALUES ('h', 'x', 'html')")
        for i, text in enumerate(CHUNKS[:3]):
            store.conn.execute("INSERT INTO chunks (doc_id, chunk_index, text, char_start, char_end) "
                               "VALUES (1, ?, ?, 0, 0)", (i, text))
    path = tmp_path / "dense.npz"
    _, encoded, _ = load_or_build(store, path, MODEL, PREFIX)
    assert encoded == 3
    with store.conn:
        for i, text in enumerate(CHUNKS[3:], start=3):
            store.conn.execute("INSERT INTO chunks (doc_id, chunk_index, text, char_start, char_end) "
                               "VALUES (1, ?, ?, 0, 0)", (i, text))
    grown, encoded, _ = load_or_build(store, path, MODEL, PREFIX)
    assert encoded == 2  # only the new chunks were embedded

    full = DenseIndex(MODEL, PREFIX)
    full.add(list(range(1, 6)), CHUNKS)
    assert grown.ids.tolist() == full.ids.tolist()
    assert np.allclose(grown.vecs, full.vecs, atol=1e-4)
    for query in ["Who manufactures the wafers?", "How much did revenue grow?"]:
        assert [c for c, _ in grown.search(query, 3)] == [c for c, _ in full.search(query, 3)]

    with store.conn:
        store.conn.execute("DELETE FROM chunks WHERE chunk_index = 0")
    shrunk, encoded, _ = load_or_build(store, path, MODEL, PREFIX)
    assert encoded == 0 and sorted(shrunk.ids.tolist()) == [2, 3, 4, 5]  # deleted chunk dropped, nothing re-embedded
    store.close()
