"""Step 3: leak check between the training questions and the evaluation set (see train/README.md).

Reads train/query_types_draft.csv (every written question) and eval/queries.csv (read only).
A training question is removed if
  - its cosine similarity to any evaluation question is above 0.85 (BAAI/bge-small-en-v1.5, the project's
    dense model, WITHOUT the query prefix: question vs question is a symmetric comparison), or
  - it shares 5 or more consecutive words with an evaluation question (case and punctuation ignored).
Writes train/query_types.csv (the questions kept = the training set) and train/removed_leaks.csv (the
questions removed, each with its closest evaluation question and the reason).
Prints the number removed, the highest remaining similarity and the final count per type.
If a type drops below 50, write replacements in the draft file and run this again.

Usage:  python train/check_leakage.py [--cpu]
"""
from __future__ import annotations

import csv
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Callable

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

THRESHOLD = 0.85
NGRAM = 5
MIN_PER_TYPE = 50
TYPES = ["exact", "semantic", "temporal", "relational", "multi_hop", "contradiction", "unanswerable"]


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+(?:'[a-z]+)?", text.lower().replace("’", "'"))


def shared_run(a: str, b: str, n: int = NGRAM) -> str | None:
    """The first run of n consecutive words that a and b share, or None."""
    wa, wb = words(a), words(b)
    grams_b = {tuple(wb[i:i + n]) for i in range(len(wb) - n + 1)}
    return next((" ".join(wa[i:i + n]) for i in range(len(wa) - n + 1) if tuple(wa[i:i + n]) in grams_b), None)


def find_leaks(train: list[str], evals: list[str], encode: Callable[[list[str]], np.ndarray],
               threshold: float = THRESHOLD, n: int = NGRAM) -> list[dict]:
    """One result per training question: best-matching eval index, its cosine, and why it leaks ('' = kept).
    encode must return L2-normalised rows."""
    t, e = encode(train), encode(evals)
    sims = t @ e.T
    results = []
    for i, q in enumerate(train):
        best = int(np.argmax(sims[i]))
        reasons, match = [], best
        if sims[i, best] > threshold:
            reasons.append(f"cosine {sims[i, best]:.3f} > {threshold}")
        for j, ev in enumerate(evals):
            run = shared_run(q, ev, n)
            if run:
                reasons.append(f'shares {n} words: "{run}"')
                if not sims[i, best] > threshold:
                    match = j  # report the question the words come from
                break
        results.append({"eval_index": match, "cosine": float(sims[i, match]), "reason": "; ".join(reasons)})
    return results


def bge_encoder(device: str | None = None) -> Callable[[list[str]], np.ndarray]:
    from investigator.config import load_config
    from investigator.retrieval.dense import DenseIndex

    dn = load_config()["retrieval"]["dense"]
    index = DenseIndex(dn["model"], query_prefix="", batch_size=dn["batch_size"], device=device)
    return index._encode  # normalised embeddings, no prefix


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    with open(ROOT / "train" / "query_types_draft.csv", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    with open(ROOT / "eval" / "queries.csv", encoding="utf-8", newline="") as fh:
        evals = list(csv.DictReader(fh))
    results = find_leaks([r["question"] for r in rows], [e["query"] for e in evals],
                                  bge_encoder("cpu" if "--cpu" in sys.argv else None))

    kept = [r for r, res in zip(rows, results) if not res["reason"]]
    removed = [{"train_id": r["train_id"], "question": r["question"], "query_type": r["query_type"],
                "matched_eval_id": evals[res["eval_index"]]["id"],
                "matched_eval_question": evals[res["eval_index"]]["query"],
                "cosine": f"{res['cosine']:.3f}", "reason": res["reason"]}
               for r, res in zip(rows, results) if res["reason"]]
    with open(ROOT / "train" / "query_types.csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(kept)
    with open(ROOT / "train" / "removed_leaks.csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["train_id", "question", "query_type", "matched_eval_id",
                                           "matched_eval_question", "cosine", "reason"])
        w.writeheader()
        w.writerows(removed)

    top = max(((res["cosine"], r, evals[res["eval_index"]]) for r, res in zip(rows, results) if not res["reason"]),
              key=lambda x: x[0], default=None)
    print(f"Checked {len(rows)} training questions against {len(evals)} evaluation questions")
    print(f"Removed: {len(removed)} (cosine > {THRESHOLD}: {sum('cosine' in r['reason'] for r in removed)}, "
          f"{NGRAM}+ shared words: {sum('shares' in r['reason'] for r in removed)}) -> train/removed_leaks.csv")
    for r in removed:
        print(f"  {r['train_id']} [{r['query_type']}] {r['question']}\n      ~ {r['matched_eval_id']}: "
              f"{r['matched_eval_question']}  ({r['reason']})")
    if top:
        print(f"Highest remaining similarity: {top[0]:.3f}  ({top[1]['train_id']}: {top[1]['question']}  ~  "
              f"{top[2]['id']}: {top[2]['query']})")
    counts = Counter(r["query_type"] for r in kept)
    print("Final count per type: " + ", ".join(f"{t} {counts[t]}" for t in TYPES) + f"  (total {len(kept)})")
    low = [t for t in TYPES if counts[t] < MIN_PER_TYPE]
    if low:
        print(f"BELOW {MIN_PER_TYPE}: {', '.join(low)} - write replacements in query_types_draft.csv and run again")


if __name__ == "__main__":
    main()
