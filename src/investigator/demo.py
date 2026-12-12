"""Upload and removal for the demo app (app/app.py), kept out of Streamlit so it can be tested.

upload: ingest_file (exact + near-duplicate check, doc classifier, entities/relations), mark the document
uploaded = 1, then add only its chunks to the in-memory BM25 and dense indexes and refresh the router's
filters, so the document is searchable at once. The saved index files are not touched: on the next start
load_or_build reconciles them with the store.
remove_uploaded: delete every uploaded document (chunks, facts, entities, relations, near-duplicate rows) and take
its chunks out of the indexes, which restores the evaluation corpus.
"""
from __future__ import annotations

import time
from pathlib import Path

from .ingestion.pipeline import ingest_file


def upload(store, path: Path, metadata: dict, cfg: dict, indexes: dict, router,
           doc_classifier=None, extractor=None) -> dict:
    ch = cfg["chunking"]
    t0 = time.perf_counter()
    res = ingest_file(store, path, metadata, ch["chunk_words"], ch["overlap_words"], cfg["dedup"],
                      doc_classifier, extractor)
    doc_id, added = res.doc_id, res.status == "added"
    if added:  # an exact duplicate points at an existing (evaluation) document: never mark that one
        with store.conn:
            store.conn.execute("UPDATE documents SET uploaded = 1 WHERE doc_id = ?", (doc_id,))
    ingest_s = time.perf_counter() - t0

    index_s = 0.0
    if added:
        rows = [tuple(r) for r in store.conn.execute(
            "SELECT chunk_id, text FROM chunks WHERE doc_id = ? ORDER BY chunk_id", (doc_id,))]
        t1 = time.perf_counter()
        for name in ("bm25", "dense"):
            if name in indexes:
                indexes[name].add_chunks(rows)
        router.refresh(store)
        index_s = time.perf_counter() - t1

    q = lambda sql: store.conn.execute(sql, (doc_id,)).fetchone()[0]  # noqa: E731
    near = [dict(r) for r in store.conn.execute(
        "SELECT CASE WHEN id_a = ? THEN id_b ELSE id_a END AS other_doc, jaccard_estimate, containment_estimate "
        "FROM near_duplicates WHERE level = 'document' AND ? IN (id_a, id_b) ORDER BY containment_estimate DESC",
        (doc_id, doc_id))]
    for n in near:
        other = store.conn.execute("SELECT ticker, form_type, period_of_report, source_path FROM documents "
                                   "WHERE doc_id = ?", (n["other_doc"],)).fetchone()
        n.update({k: other[k] for k in other.keys()} if other else {})
    return {
        "doc_id": doc_id, "status": res.status, "n_chunks": res.n_chunks, "n_facts": res.n_facts,
        "doc_class": q("SELECT doc_class FROM documents WHERE doc_id = ?"),
        "near_duplicates": near if added else [],
        "near_duplicate_chunks": q("SELECT COUNT(*) FROM near_duplicates WHERE level = 'chunk' AND (id_a IN "
                                   "(SELECT chunk_id FROM chunks WHERE doc_id = ?1) OR id_b IN "
                                   "(SELECT chunk_id FROM chunks WHERE doc_id = ?1))") if added else 0,
        "entities": q("SELECT COUNT(*) FROM entities WHERE doc_id = ?"),
        "relations": q("SELECT COUNT(*) FROM relations WHERE doc_id = ?"),
        "ingest_s": ingest_s, "index_s": index_s,
    }


def remove_uploaded(store, indexes: dict, router) -> dict:
    """Delete all uploaded documents from the store and the indexes. Returns what was removed."""
    docs = [r[0] for r in store.conn.execute("SELECT doc_id FROM documents WHERE uploaded = 1")]
    chunk_ids = [r[0] for r in store.conn.execute(
        f"SELECT chunk_id FROM chunks WHERE doc_id IN ({','.join('?' * len(docs))})", docs)] if docs else []
    paths = [r[0] for r in store.conn.execute("SELECT source_path FROM documents WHERE uploaded = 1")]
    with store.conn:
        for doc_id in docs:
            store.delete_document(doc_id)
    for name in ("bm25", "dense"):
        if name in indexes:
            indexes[name].remove_chunks(chunk_ids)
    router.refresh(store)
    for p in paths:  # the uploaded copies (app saves them under processed_dir/uploads)
        if "uploads" in Path(p).parts:
            Path(p).unlink(missing_ok=True)
    return {"documents": len(docs), "chunks": len(chunk_ids)}
