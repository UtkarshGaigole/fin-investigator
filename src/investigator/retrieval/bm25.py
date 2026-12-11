"""BM25 keyword retrieval, written from scratch (standard library only).

score(q, d) = sum over query terms t of
    idf(t) * tf(t,d) * (k1 + 1) / (tf(t,d) + k1 * (1 - b + b * len(d) / avgdl))
idf(t) = ln(1 + (N - n(t) + 0.5) / (n(t) + 0.5))      (never negative, as in Lucene)
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

# Order matters: form names ("10-k"), then numbers with separators ("92,279", "1.5"), then plain words.
TOKEN_RE = re.compile(r"\d+-[a-z](?![a-z0-9])|\d+(?:[.,]\d+)+|[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    """Lower-case; keep '92,279' and '10-K' as one token; keep stop words (IDF already weighs them ~0)."""
    return TOKEN_RE.findall(text.lower())


class BM25Index:
    def __init__(self, k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.doc_terms: dict[int, Counter] = {}             # chunk_id -> term counts (what we save)
        self.postings: dict[str, dict[int, int]] = defaultdict(dict)  # term -> {chunk_id: tf}
        self.doc_len: dict[int, int] = {}
        self.total_len = 0

    def __len__(self) -> int:
        return len(self.doc_len)

    def add(self, chunk_id: int, text: str) -> None:
        """Add one chunk; everything else stays as it is (incremental, requirement A7)."""
        self._add_counts(chunk_id, Counter(tokenize(text)))

    def _add_counts(self, chunk_id: int, counts: Counter) -> None:
        if chunk_id in self.doc_len:
            raise ValueError(f"chunk {chunk_id} is already indexed")
        self.doc_terms[chunk_id] = counts
        for term, tf in counts.items():
            self.postings[term][chunk_id] = tf
        n = sum(counts.values())
        self.doc_len[chunk_id] = n
        self.total_len += n

    def idf(self, term: str) -> float:
        n = len(self.postings.get(term, ()))
        return math.log(1 + (len(self) - n + 0.5) / (n + 0.5))

    def scores(self, query: str) -> dict[int, float]:
        """BM25 score of every chunk that shares at least one term with the query."""
        if not self.doc_len:
            return {}
        avgdl = self.total_len / len(self)
        out: dict[int, float] = defaultdict(float)
        for term in tokenize(query):  # a repeated query word counts again, as in rank_bm25
            idf = self.idf(term)
            for cid, tf in self.postings.get(term, {}).items():
                norm = self.k1 * (1 - self.b + self.b * self.doc_len[cid] / avgdl)
                out[cid] += idf * tf * (self.k1 + 1) / (tf + norm)
        return out

    def search(self, query: str, k: int = 10) -> list[tuple[int, float]]:
        """Top-k (chunk_id, score), best first; ties broken by the lower chunk_id."""
        return sorted(self.scores(query).items(), key=lambda kv: (-kv[1], kv[0]))[:k]

    # ---------- persistence ----------
    def save(self, path: Path | str) -> None:
        data = {"tokenizer": TOKEN_RE.pattern, "docs": {str(c): dict(t) for c, t in self.doc_terms.items()}}
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_name(path.name + ".part")  # a crash mid-write never leaves a broken index
        part.write_text(json.dumps(data), encoding="utf-8")
        part.replace(path)

    @classmethod
    def load(cls, path: Path | str, k1: float = 1.5, b: float = 0.75) -> "BM25Index | None":
        """The saved index, or None if there is none or it was made by a different tokenizer."""
        path = Path(path)
        if not path.exists():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("tokenizer") != TOKEN_RE.pattern:
            return None
        index = cls(k1, b)
        for cid, counts in data["docs"].items():
            index._add_counts(int(cid), Counter(counts))
        return index


def load_or_build(store, path: Path | str, k1: float, b: float) -> BM25Index:
    """Load the saved index and add only the chunks that are new in the store.

    Chunks that left the store (re-ingest, re-chunk) cannot be taken out of IDF cheaply,
    so then the index is rebuilt from scratch. The result is saved when anything changed.
    """
    ids = {r[0] for r in store.conn.execute("SELECT chunk_id FROM chunks")}
    index = BM25Index.load(path, k1, b)
    if index is None or not set(index.doc_len) <= ids:
        index = BM25Index(k1, b)
    new = ids - set(index.doc_len)
    if new:
        for chunk_id, text in store.conn.execute("SELECT chunk_id, text FROM chunks ORDER BY chunk_id"):
            if chunk_id in new:
                index.add(chunk_id, text)
        index.save(path)
    return index
