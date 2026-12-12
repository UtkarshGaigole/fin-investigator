"""Document-type classifier (requirement A2): leave-one-company-out evaluation, then train on all and save.

    python scripts/train_doc_classifier.py

1. Five folds: train on the chunks of 4 companies, test on the 5th. Prints document accuracy (majority vote of
   the chunks) and chunk accuracy per held-out company, and confusion tables over all folds.
2. Trains on every labelled chunk, saves to paths.doc_type_model, and fills documents.doc_class for every stored
   document (new documents get it at ingestion).
"""
from __future__ import annotations

import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from investigator.classify.doc_type import (CLASSES, DocTypeClassifier, label_from_metadata,  # noqa: E402
                                            leave_one_company_out, majority_vote)
from investigator.config import load_config  # noqa: E402
from investigator.store.metadata_store import MetadataStore  # noqa: E402


def confusion(title: str, pairs: list[tuple[str, str]]) -> None:
    print(f"\n{title} (rows: true, columns: predicted)")
    print(f"  {'':15}" + "".join(f"{c[:13]:>14}" for c in CLASSES))
    for t in CLASSES:
        print(f"  {t:15}" + "".join(f"{sum(g == t and p == q for g, p in pairs):>14}" for q in CLASSES))


def main() -> None:
    cfg = load_config()
    store = MetadataStore(cfg["paths"]["database"])
    rows = []
    for doc_id, ticker, form, doc_type, text in store.conn.execute(
            "SELECT d.doc_id, d.ticker, d.form_type, d.doc_type, c.text FROM chunks c JOIN documents d USING (doc_id) "
            "WHERE d.file_format != 'xbrl_json' ORDER BY c.chunk_id"):
        label = label_from_metadata(form, doc_type)
        if label:
            rows.append({"doc_id": doc_id, "ticker": ticker, "text": text, "label": label})
    docs = {r["doc_id"]: r["label"] for r in rows}
    print(f"{len(rows)} chunks, {len(docs)} documents; per type: "
          + ", ".join(f"{c} {sum(v == c for v in docs.values())}" for c in CLASSES))

    t0 = time.perf_counter()
    chunk_pairs, doc_pairs = [], []
    print(f"\n{'held out':9} {'docs':>5} {'doc acc':>8} {'chunks':>7} {'chunk acc':>10}  wrong documents")
    for ticker, train, test in leave_one_company_out(rows):
        assert not {r["doc_id"] for r in train} & {r["doc_id"] for r in test}  # no document on both sides
        model = DocTypeClassifier().fit([r["text"] for r in train], [r["label"] for r in train])
        labels, probs = model.predict_chunks([r["text"] for r in test])
        by_doc = defaultdict(lambda: ([], defaultdict(float)))
        for r, lab, p in zip(test, labels, probs):
            by_doc[r["doc_id"]][0].append(lab)
            for c, v in p.items():
                by_doc[r["doc_id"]][1][c] += v
            chunk_pairs.append((r["label"], lab))
        fold = [(docs[d], majority_vote(labs, sums)) for d, (labs, sums) in by_doc.items()]
        doc_pairs += fold
        wrong = [f"doc {d} {docs[d]}->{majority_vote(labs, sums)}" for d, (labs, sums) in by_doc.items()
                 if docs[d] != majority_vote(labs, sums)]
        chunk_acc = sum(r["label"] == lab for r, lab in zip(test, labels)) / len(test)
        print(f"{ticker:9} {len(fold):>5} {sum(g == p for g, p in fold) / len(fold):>8.3f} {len(test):>7} "
              f"{chunk_acc:>10.3f}  {'; '.join(wrong) or '-'}")
    print(f"{'ALL':9} {len(doc_pairs):>5} {sum(g == p for g, p in doc_pairs) / len(doc_pairs):>8.3f} "
          f"{len(chunk_pairs):>7} {sum(g == p for g, p in chunk_pairs) / len(chunk_pairs):>10.3f}")
    print(f"(5 folds in {time.perf_counter() - t0:.1f} s)")
    confusion("Documents, all folds", doc_pairs)
    confusion("Chunks, all folds", chunk_pairs)

    model = DocTypeClassifier().fit([r["text"] for r in rows], [r["label"] for r in rows])
    model.save(cfg["paths"]["doc_type_model"])
    chunks_of = defaultdict(list)
    for doc_id, text in store.conn.execute(
            "SELECT c.doc_id, c.text FROM chunks c JOIN documents d USING (doc_id) WHERE d.file_format != 'xbrl_json'"):
        chunks_of[doc_id].append(text)
    with store.conn:
        for doc_id, texts in chunks_of.items():
            store.conn.execute("UPDATE documents SET doc_class = ? WHERE doc_id = ?",
                               (model.predict_document(texts), doc_id))
    print(f"\nFinal model (all {len(rows)} chunks) saved to {Path(cfg['paths']['doc_type_model']).relative_to(ROOT)}; "
          f"doc_class filled for {len(chunks_of)} documents")
    store.close()


if __name__ == "__main__":
    main()
