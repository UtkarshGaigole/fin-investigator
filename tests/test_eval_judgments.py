"""Hand judgments in scripts/eval_retrieval.py: pieces stay required, any one alternative finds a piece."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from eval_retrieval import GOLD_SQL, apply_judgments, gold_chunks, score  # noqa: E402
from investigator.store.metadata_store import MetadataStore  # noqa: E402

DOCS = [("AMD", "0000002488-26-000018"), ("AMD", "0000002488-26-000191"), ("NVDA", "0001045810-26-000021")]
CHUNKS = [  # chunk_id = position + 1
    (1, "We rely on TSMC for all wafers."),   # AMD 10-K: contains the quote
    (2, "We rely on TSMC for all wafers."),   # AMD 10-Q: same text (lenient match), judged no
    (2, "AMD names TSMC differently here."),  # AMD 10-Q: judged yes
    (3, "We utilize foundries such as TSMC."),  # NVDA 10-K: contains the quote
    (3, "Unrelated NVIDIA text."),            # NVDA: judged yes, still an alternative of the NVDA piece
]
EVIDENCE = "0000002488-26-000018|Item 1A|rely on TSMC; 0001045810-26-000021|Item 1|utilize foundries"


def test_judgments_add_and_remove_alternatives_per_piece(tmp_path):
    store = MetadataStore(tmp_path / "t.db")
    with store.conn:
        for i, (ticker, acc) in enumerate(DOCS, start=1):
            store.conn.execute("INSERT INTO documents (content_hash, source_path, file_format, ticker, accession) "
                               "VALUES (?, 'x', 'html', ?, ?)", (f"h{i}", ticker, acc))
        for i, (doc_id, text) in enumerate(CHUNKS):
            store.conn.execute("INSERT INTO chunks (doc_id, chunk_index, text, char_start, char_end) "
                               "VALUES (?, ?, ?, 0, 0)", (doc_id, i, text))
    judgments = tmp_path / "j.csv"
    judgments.write_text("query_id,chunk_id,relevant,reason,judged_by,verified\n"
                         "q13,2,no,10-Q not asked,x,yes\nq13,3,yes,AMD,x,yes\nq13,5,yes,NVDA,x,no\n", encoding="utf-8")
    rows = [{"id": "q13", "gold_evidence": EVIDENCE}]
    for scoring in GOLD_SQL:
        rows[0][scoring] = gold_chunks(store, EVIDENCE, scoring)
    assert rows[0]["lenient"] == [{1, 2}, {4}]               # before: the 10-Q copy counts under lenient

    assert apply_judgments(store, rows, judgments) == 3
    assert rows[0]["strict"] == [{1, 3}, {4, 5}]
    assert rows[0]["lenient"] == [{1, 3}, {4, 5}]             # judged no (2) removed, yes added to its company

    _, (hit, rr, ev_recall, complete) = score(rows[0]["strict"], [3, 9, 9])
    assert (hit, rr, ev_recall, complete) == (1.0, 1.0, 0.5, 0.0)  # one alternative finds the AMD piece only
    _, (_, _, ev_recall, complete) = score(rows[0]["strict"], [3, 5])
    assert (ev_recall, complete) == (1.0, 1.0)                     # one alternative per piece: complete
    _, (hit, *_rest) = score(rows[0]["lenient"], [2])
    assert hit == 0.0                                              # judged no never counts
    store.close()
