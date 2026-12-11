"""Reciprocal Rank Fusion (Cormack et al., 2009).

score(d) = sum over ranked lists i of  w_i / (k + rank_i(d))      (rank starts at 1; absent = no term)
Only ranks count, so BM25 scores and cosine similarities never have to be put on one scale.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Sequence


def rrf(ranked_lists: Sequence[Sequence[int]], k: int = 60,
        weights: Sequence[float] | None = None) -> list[tuple[int, float]]:
    """Fuse any number of ranked id lists. Returns (id, score), best first; ties by the lower id."""
    weights = weights or [1.0] * len(ranked_lists)
    if len(weights) != len(ranked_lists):
        raise ValueError("one weight per ranked list")
    scores: dict[int, float] = defaultdict(float)
    for ranked, w in zip(ranked_lists, weights):
        for rank, doc_id in enumerate(ranked, start=1):
            scores[doc_id] += w / (k + rank)
    return sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))


def fused_search(indexes: dict, query: str, k: int, candidates: int, rrf_k: int = 60,
                 weights: dict[str, float] | None = None, allowed: set[int] | None = None) -> list[tuple[int, float]]:
    """Top `candidates` from each index (name -> object with .search), fused with (weighted) RRF, top k."""
    names = [n for n in indexes if not weights or weights.get(n, 0) > 0]
    lists = [[cid for cid, _ in indexes[n].search(query, candidates, allowed)] for n in names]
    return rrf(lists, rrf_k, [weights[n] for n in names] if weights else None)[:k]
