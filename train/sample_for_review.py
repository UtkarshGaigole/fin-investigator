"""Step 4: human check of the training labels (see train/README.md).

First run: picks 10 questions per type from train/query_types.csv (70 in total, seed 42), shuffles them so the
type cannot be guessed from the order, and saves train/review_sample.csv with an empty column my_label.
The file does NOT contain our label: label each question yourself, using the definitions in the README.

Next runs (file exists): prints the agreement between my_label and our label, overall and per type, plus
Cohen's kappa and every disagreement. An existing review file is never overwritten.

Usage:  python train/sample_for_review.py
"""
from __future__ import annotations

import csv
import random
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TRAIN = ROOT / "train" / "query_types.csv"
REVIEW = ROOT / "train" / "review_sample.csv"
SEED, PER_TYPE = 42, 10
TYPES = ["exact", "semantic", "temporal", "relational", "multi_hop", "contradiction", "unanswerable"]


def make_sample(rows: list[dict], per_type: int = PER_TYPE, seed: int = SEED) -> list[dict]:
    rng = random.Random(seed)
    picked = []
    for t in TYPES:
        picked += rng.sample([r for r in rows if r["query_type"] == t], per_type)
    rng.shuffle(picked)
    return [{"train_id": r["train_id"], "question": r["question"], "my_label": ""} for r in picked]


def agreement(pairs: list[tuple[str, str]]) -> tuple[float, float]:
    """(share of (ours, mine) pairs that agree, Cohen's kappa)."""
    n = len(pairs)
    observed = sum(a == b for a, b in pairs) / n
    ours, mine = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
    expected = sum(ours[t] * mine[t] for t in ours) / n ** 2  # agreement expected by chance
    return observed, (observed - expected) / (1 - expected) if expected < 1 else 1.0


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    with open(TRAIN, encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    if not REVIEW.exists():
        with open(REVIEW, "w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=["train_id", "question", "my_label"])
            w.writeheader()
            w.writerows(make_sample(rows))
        print(f"Saved {len(TYPES) * PER_TYPE} questions to {REVIEW.relative_to(ROOT)} (seed {SEED}).")
        print("Fill in my_label (one of: " + ", ".join(TYPES) + "), then run this script again.")
        return

    ours = {r["train_id"]: r["query_type"] for r in rows}
    with open(REVIEW, encoding="utf-8", newline="") as fh:
        review = list(csv.DictReader(fh))
    labelled = [r for r in review if r["my_label"].strip()]
    wrong = [r["my_label"] for r in labelled if r["my_label"].strip() not in TYPES]
    if wrong:
        sys.exit(f"Unknown labels: {sorted(set(wrong))}. Use one of: {', '.join(TYPES)}")
    if not labelled:
        sys.exit(f"No my_label filled in yet in {REVIEW.relative_to(ROOT)}.")
    pairs = [(ours[r["train_id"]], r["my_label"].strip()) for r in labelled]
    overall, kappa = agreement(pairs)
    print(f"Labelled: {len(labelled)} of {len(review)}")
    print(f"Agreement overall: {overall:.1%}  (Cohen's kappa {kappa:.2f})")
    print("Per type (our label):")
    for t in TYPES:
        sub = [p for p in pairs if p[0] == t]
        if sub:
            print(f"  {t:14} {sum(a == b for a, b in sub)}/{len(sub)}")
    print("Disagreements:")
    for r, (a, b) in zip(labelled, pairs):
        if a != b:
            print(f"  {r['train_id']} ours={a} mine={b}: {r['question']}")


if __name__ == "__main__":
    main()
