"""Dense retrieval: sentence-transformers embeddings + exact search (numpy dot product).

Embeddings are L2-normalised, so cosine similarity = dot product.
bge models need an instruction prefix on the QUESTION only; chunks are encoded without it.
"""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np


class DenseIndex:
    def __init__(self, model_name: str, query_prefix: str = "", batch_size: int = 64, device: str | None = None):
        import torch  # imported here so BM25-only code does not pay for loading torch
        from sentence_transformers import SentenceTransformer

        self.model_name, self.query_prefix, self.batch_size = model_name, query_prefix, batch_size
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.model = SentenceTransformer(model_name, device=self.device)
        self.ids = np.zeros(0, dtype=np.int64)
        self.vecs = np.zeros((0, self.model.get_embedding_dimension()), dtype=np.float32)

    def __len__(self) -> int:
        return len(self.ids)

    def _encode(self, texts: list[str]) -> np.ndarray:
        return self.model.encode(texts, batch_size=self.batch_size, normalize_embeddings=True,
                                 convert_to_numpy=True, show_progress_bar=False).astype(np.float32)

    def add(self, chunk_ids: list[int], texts: list[str]) -> None:
        """Encode only these chunks and append them (incremental, requirement A7). No prefix on chunks."""
        if set(chunk_ids) & set(self.ids.tolist()):
            raise ValueError("some chunks are already indexed")
        if chunk_ids:
            self.ids = np.concatenate([self.ids, np.asarray(chunk_ids, dtype=np.int64)])
            self.vecs = np.vstack([self.vecs, self._encode(texts)])

    def add_chunks(self, chunks) -> None:
        """Add (chunk_id, text) pairs: only these are encoded, then appended (same interface as BM25Index)."""
        chunks = list(chunks)
        self.add([c for c, _ in chunks], [t for _, t in chunks])

    def remove_chunks(self, chunk_ids) -> None:
        """Drop these chunks' vectors (demo uploads); nothing is re-encoded."""
        keep = ~np.isin(self.ids, list(chunk_ids))
        self.ids, self.vecs = self.ids[keep], self.vecs[keep]

    def count_truncated(self, texts: list[str]) -> int:
        """How many texts exceed the model's token limit (bge: 512); the model ignores the rest of those."""
        lengths = (len(ids) for ids in self.model.tokenizer(texts, add_special_tokens=True, verbose=False)["input_ids"])
        return sum(1 for n in lengths if n > self.model.max_seq_length)

    def encode_query(self, query: str) -> np.ndarray:
        return self._encode([self.query_prefix + query])[0]

    def similarity(self, a: str, b: str) -> float:
        """Cosine similarity of two plain texts (no prefix); used by the tests."""
        va, vb = self._encode([a, b])
        return float(va @ vb)

    def search(self, query: str, k: int = 10, allowed: set[int] | None = None) -> list[tuple[int, float]]:
        """Exact top-k (chunk_id, cosine), best first; allowed = filter (router).
        shortcut: scans every vector, switch to FAISS past ~1M chunks."""
        rows = np.arange(len(self)) if allowed is None else np.flatnonzero(np.isin(self.ids, list(allowed)))
        if not len(rows):
            return []
        scores = self.vecs[rows] @ self.encode_query(query)
        top = np.argpartition(-scores, min(k, len(scores)) - 1)[:k]
        top = top[np.lexsort((self.ids[rows][top], -scores[top]))]  # best first; ties by lower chunk_id
        return [(int(self.ids[rows[i]]), float(scores[i])) for i in top]

    # ---------- persistence ----------
    def save(self, path: Path | str) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_name(path.name + ".part.npz")  # a crash mid-write never leaves a broken file
        np.savez(part, ids=self.ids, vecs=self.vecs, model=np.array(self.model_name))
        part.replace(path)

    def load_vectors(self, path: Path | str) -> bool:
        """Fill ids/vecs from a saved file made by the same model. False if missing or another model."""
        path = Path(path)
        if not path.exists():
            return False
        with np.load(path) as data:
            if str(data["model"]) != self.model_name:
                return False
            self.ids, self.vecs = data["ids"], data["vecs"]
        return True


def load_or_build(store, path: Path | str, model_name: str, query_prefix: str = "",
                  batch_size: int = 64, device: str | None = None) -> tuple[DenseIndex, int, float]:
    """Load saved embeddings and encode only chunks that are new in the store.

    If chunks left the store (re-ingest, re-chunk) their vectors are dropped; nothing else is recomputed.
    Returns the index, how many chunks were encoded now, and the seconds that encoding took.
    """
    index = DenseIndex(model_name, query_prefix, batch_size, device)
    store_ids = {r[0] for r in store.conn.execute("SELECT chunk_id FROM chunks")}
    changed = False
    if index.load_vectors(path):
        keep = np.isin(index.ids, list(store_ids))
        if not keep.all():
            index.ids, index.vecs, changed = index.ids[keep], index.vecs[keep], True
    new = store_ids - set(index.ids.tolist())
    encode_seconds = 0.0
    if new:
        rows = [(cid, text) for cid, text in store.conn.execute("SELECT chunk_id, text FROM chunks ORDER BY chunk_id")
                if cid in new]
        t0 = time.perf_counter()
        index.add([cid for cid, _ in rows], [text for _, text in rows])
        encode_seconds = time.perf_counter() - t0
        changed = True
    if changed:
        index.save(path)
    return index, len(new), encode_seconds
