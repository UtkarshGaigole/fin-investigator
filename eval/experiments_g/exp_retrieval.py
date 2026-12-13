"""Requirement G, part 1: retrieval experiments on a scratch copy of data/processed (never the real one).

Scoring = scripts/eval_retrieval.py's own functions (load_questions, score), Recall@10 / MRR over the questions
with gold. Router = the system's router (build_router(cfg defaults, facts=True), as in generation/answer.py).

Usage:
  python exp_retrieval.py chunk  WORK WORDS OVERLAP      (WORK = fresh copy of the base processed dir)
  python exp_retrieval.py embed  WORK MODEL [PREFIX]
  python exp_retrieval.py ann    WORK
Writes WORK/result_<name>.json.
"""
from __future__ import annotations

import io
import json
import sys
import time
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # repo root
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import numpy as np  # noqa: E402

from investigator.config import load_config  # noqa: E402
from investigator.retrieval import bm25, dense  # noqa: E402
from investigator.retrieval.router import build_router, routed_search  # noqa: E402
from investigator.store.metadata_store import MetadataStore  # noqa: E402
import eval_retrieval as er  # noqa: E402

K = 10


def make_cfg(work: Path) -> dict:
    cfg = load_config()
    cfg["paths"]["database"] = work / "investigator.db"
    cfg["paths"]["bm25_index"] = work / "bm25_index.json"
    cfg["paths"]["dense_index"] = work / "dense_index.npz"
    cfg["logging"]["file"] = work / "investigator.log"
    cfg["paths"]["processed_dir"] = work
    return cfg


def evaluate(search, questions) -> dict:
    """{scoring: {'n', 'recall', 'mrr', 'ms_per_q'}} on all questions with gold."""
    out = {s: [] for s in er.GOLD_SQL}
    t = 0.0
    for row in questions:
        t0 = time.perf_counter()
        ranked = [cid for cid, _ in search(row["query"], K)]
        t += time.perf_counter() - t0
        for s in er.GOLD_SQL:
            _, res = er.score(row[s], ranked)
            if res:
                out[s].append(res)
    return {s: {"n": len(r), "recall": sum(x[0] for x in r) / len(r), "mrr": sum(x[1] for x in r) / len(r),
                "ms_per_q": 1000 * t / len(questions)} for s, r in out.items()}


def methods(cfg, store, bm_index, dn_index, questions) -> dict:
    fu = cfg["retrieval"]["fusion"]
    router = build_router(store, cfg, facts=True)
    indexes = {"bm25": bm_index, "dense": dn_index, "facts": router.facts}
    for _ in range(3):
        dn_index.encode_query("warm-up")
    with redirect_stdout(io.StringIO()):
        return {"bm25": evaluate(bm_index.search, questions),
                "dense": evaluate(dn_index.search, questions),
                "router": evaluate(lambda q, k: routed_search(router, indexes, q, k, fu["candidates"],
                                                              fu["rrf_k"])[0], questions)}


def chunk(work: Path, words: int, overlap: int) -> dict:
    from investigator.dedup.minhash import detect_with_config
    from investigator.extraction.relations import build_extractor
    from investigator.ingestion.pipeline import rechunk_document
    cfg = make_cfg(work)
    cfg["chunking"].update(chunk_words=words, overlap_words=overlap)
    store = MetadataStore(cfg["paths"]["database"])
    extractor = build_extractor(cfg)
    t0 = time.perf_counter()
    docs = store.conn.execute("SELECT doc_id FROM documents WHERE file_format != 'xbrl_json'").fetchall()
    skipped = 0
    for (doc_id,) in docs:
        try:
            rechunk_document(store, doc_id, words, overlap, extractor)
        except ValueError:
            skipped += 1
    detect_with_config(store, cfg["dedup"])
    rechunk_s = time.perf_counter() - t0
    cfg["paths"]["bm25_index"].unlink(missing_ok=True)
    cfg["paths"]["dense_index"].unlink(missing_ok=True)
    bm = cfg["retrieval"]["bm25"]
    t0 = time.perf_counter()
    bm_index = bm25.load_or_build(store, cfg["paths"]["bm25_index"], bm["k1"], bm["b"], bm["remove_query_stopwords"])
    bm25_s = time.perf_counter() - t0
    dn = cfg["retrieval"]["dense"]
    t0 = time.perf_counter()
    dn_index, encoded, encode_s = dense.load_or_build(store, cfg["paths"]["dense_index"], dn["model"],
                                                      dn["query_prefix"], dn["batch_size"])
    dense_s = time.perf_counter() - t0
    texts = [t for (t,) in store.conn.execute("SELECT text FROM chunks")]
    lens = [len(t.split()) for t in texts]
    truncated = dn_index.count_truncated(texts)
    with redirect_stdout(io.StringIO()):
        questions = er.load_questions(store)
    res = {"setting": f"{words}/{overlap}", "docs_rechunked": len(docs) - skipped, "docs_skipped": skipped,
           "chunks": len(texts), "median_words": float(np.median(lens)),
           "over_512_tokens": truncated, "over_512_share": truncated / len(texts),
           "rechunk_s": rechunk_s, "bm25_build_s": bm25_s, "dense_encode_s": encode_s,
           "dense_total_s": dense_s, "device": dn_index.device,
           "results": methods(cfg, store, bm_index, dn_index, questions)}
    store.close()
    return res


def embed(work: Path, model: str, prefix: str) -> dict:
    cfg = make_cfg(work)
    cfg["retrieval"]["dense"].update(model=model, query_prefix=prefix)
    cfg["paths"]["dense_index"] = work / f"dense_{model.split('/')[-1]}.npz"
    cfg["paths"]["dense_index"].unlink(missing_ok=True)
    store = MetadataStore(cfg["paths"]["database"])
    bm = cfg["retrieval"]["bm25"]
    bm_index = bm25.load_or_build(store, cfg["paths"]["bm25_index"], bm["k1"], bm["b"], bm["remove_query_stopwords"])
    dn = cfg["retrieval"]["dense"]
    t0 = time.perf_counter()
    dn_index, encoded, encode_s = dense.load_or_build(store, cfg["paths"]["dense_index"], model, prefix,
                                                      dn["batch_size"])
    total_s = time.perf_counter() - t0
    texts = [t for (t,) in store.conn.execute("SELECT text FROM chunks")]
    truncated = dn_index.count_truncated(texts)
    with redirect_stdout(io.StringIO()):
        questions = er.load_questions(store)
    import torch
    res = {"model": model, "prefix": prefix, "dim": int(dn_index.vecs.shape[1]), "chunks": encoded,
           "device": dn_index.device, "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else "",
           "encode_s": encode_s, "load_plus_encode_s": total_s,
           "index_mb": cfg["paths"]["dense_index"].stat().st_size / 2**20,
           "max_seq_length": dn_index.model.max_seq_length, "over_limit": truncated,
           "over_limit_share": truncated / len(texts),
           "params_m": sum(p.numel() for p in dn_index.model.parameters()) / 1e6,
           "results": methods(cfg, store, bm_index, dn_index, questions)}
    # query time split: question encoding vs the exact scan
    qs = [r["query"] for r in questions]
    t0 = time.perf_counter()
    qv = [dn_index.encode_query(q) for q in qs]
    res["query_encode_ms"] = 1000 * (time.perf_counter() - t0) / len(qs)
    t0 = time.perf_counter()
    for v in qv:
        s = dn_index.vecs @ v
        np.argpartition(-s, K)[:K]
    res["exact_scan_ms"] = 1000 * (time.perf_counter() - t0) / len(qs)
    store.close()
    return res


class HNSWIndex(dense.DenseIndex):
    """DenseIndex whose search is a faiss HNSW (inner product) index; the router's filter via an IDSelector."""

    def build_hnsw(self, m: int, ef_construction: int):
        import faiss
        faiss.omp_set_num_threads(1)  # deterministic build
        self.hnsw = faiss.IndexHNSWFlat(self.vecs.shape[1], m, faiss.METRIC_INNER_PRODUCT)
        self.hnsw.hnsw.efConstruction = ef_construction
        self.hnsw.add(np.ascontiguousarray(self.vecs))  # faiss label = row position
        self.pos = {int(c): i for i, c in enumerate(self.ids)}

    def search_vec(self, v, k, allowed=None):
        import faiss
        params = faiss.SearchParametersHNSW(efSearch=max(self.ef, k))
        if allowed is not None:
            params.sel = faiss.IDSelectorBatch(np.asarray(sorted(self.pos[c] for c in allowed if c in self.pos),
                                                          dtype=np.int64))
        d, i = self.hnsw.search(v[None, :].astype(np.float32), k, params=params)
        return [(int(self.ids[p]), float(s)) for p, s in zip(i[0], d[0]) if p >= 0]

    def search(self, query, k=10, allowed=None):
        if allowed is not None and not allowed:
            return []
        return self.search_vec(self.encode_query(query), k, allowed)


def ann(work: Path) -> dict:
    import faiss
    cfg = make_cfg(work)
    store = MetadataStore(cfg["paths"]["database"])
    bm, dn = cfg["retrieval"]["bm25"], cfg["retrieval"]["dense"]
    bm_index = bm25.load_or_build(store, cfg["paths"]["bm25_index"], bm["k1"], bm["b"], bm["remove_query_stopwords"])
    exact, encoded, _ = dense.load_or_build(store, cfg["paths"]["dense_index"], dn["model"], dn["query_prefix"],
                                            dn["batch_size"])
    assert encoded == 0, "scratch copy should hold the saved embeddings"
    with redirect_stdout(io.StringIO()):
        questions = er.load_questions(store)
    qs = [r["query"] for r in questions]
    for _ in range(3):
        exact.encode_query("warm-up")
    qv = [exact.encode_query(q) for q in qs]
    t0 = time.perf_counter()
    exact_top = []
    for v in qv:
        s = exact.vecs @ v
        top = np.argpartition(-s, K)[:K]
        exact_top.append(set(exact.ids[top].tolist()))
    exact_ms = 1000 * (time.perf_counter() - t0) / len(qv)
    # exact search the way the system calls it (full DenseIndex.search, incl. question encoding)
    exact_res = methods(cfg, store, bm_index, exact, questions)
    res = {"faiss": faiss.__version__, "vectors": len(exact), "dim": int(exact.vecs.shape[1]),
           "vectors_mb": exact.vecs.nbytes / 2**20, "exact_scan_ms": exact_ms, "exact": exact_res, "hnsw": []}
    hn = HNSWIndex(dn["model"], dn["query_prefix"], dn["batch_size"])
    hn.ids, hn.vecs = exact.ids, exact.vecs
    for m, efc in [(16, 100), (32, 200)]:
        t0 = time.perf_counter()
        hn.build_hnsw(m, efc)
        build_s = time.perf_counter() - t0
        for ef in (10, 32, 64, 128):
            hn.ef = ef
            for v in qv[:5]:
                hn.search_vec(v, K)
            t0 = time.perf_counter()
            tops = [{c for c, _ in hn.search_vec(v, K)} for v in qv]
            ms = 1000 * (time.perf_counter() - t0) / len(qv)
            overlap = sum(len(a & b) for a, b in zip(tops, exact_top)) / (K * len(qv))
            row = {"M": m, "efConstruction": efc, "efSearch": ef, "build_s": build_s, "search_ms": ms,
                   "approx_recall10": overlap}
            if ef in (10, 64):
                row["results"] = methods(cfg, store, bm_index, hn, questions)
            res["hnsw"].append(row)
            print(row, flush=True)
    store.close()
    return res


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    mode, work = sys.argv[1], Path(sys.argv[2])
    if mode == "chunk":
        res = chunk(work, int(sys.argv[3]), int(sys.argv[4]))
        name = f"chunk_{sys.argv[3]}_{sys.argv[4]}"
    elif mode == "embed":
        res = embed(work, sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else "")
        name = "embed_" + sys.argv[3].split("/")[-1]
    else:
        res = ann(work)
        name = "ann"
    (work / f"result_{name}.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
