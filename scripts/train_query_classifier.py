"""Train the question-type classifiers and report validation and test scores.

    python scripts/train_query_classifier.py

Training data: train/query_types.csv, 20% split off as validation (stratified by type, seed 42).
eval/queries.csv is the test set only: never used for training or tuning.
Saves the fine-tuned DistilBERT to models/query_type/.
"""
from __future__ import annotations

import csv
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from sklearn.metrics import accuracy_score, f1_score  # noqa: E402
from sklearn.model_selection import train_test_split  # noqa: E402

from investigator.classify.query_type import TYPES, DistilBertClassifier, TfidfLogReg  # noqa: E402

SEED = 42
MODEL_DIR = ROOT / "models" / "query_type"


def read(path: Path, text_col: str) -> tuple[list[str], list[str]]:
    with open(path, encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    return [r[text_col] for r in rows], [r["query_type"] for r in rows]


def scores(gold: list[str], pred: list[str]) -> str:
    return (f"accuracy {accuracy_score(gold, pred):.3f}  "
            f"macro-F1 {f1_score(gold, pred, labels=list(TYPES), average='macro', zero_division=0):.3f}")


def confusion(gold: list[str], pred: list[str]) -> None:
    short = [t[:6] for t in TYPES]
    print("  true \\ predicted  " + " ".join(f"{s:>6}" for s in short))
    for t in TYPES:
        row = [sum(g == t and p == q for g, p in zip(gold, pred)) for q in TYPES]
        print(f"  {t:<17} " + " ".join(f"{c:>6}" for c in row))


def main() -> None:
    texts, labels = read(ROOT / "train" / "query_types.csv", "question")
    tr_x, va_x, tr_y, va_y = train_test_split(texts, labels, test_size=0.2, stratify=labels, random_state=SEED)
    te_x, te_y = read(ROOT / "eval" / "queries.csv", "query")
    print(f"train {len(tr_x)}  validation {len(va_x)}  test {len(te_x)} (eval/queries.csv, test only)")

    for name, model in [("TF-IDF + logistic regression", TfidfLogReg(seed=SEED)),
                        ("DistilBERT (4 epochs, lr 2e-5, batch 16, max length 64)", DistilBertClassifier(seed=SEED))]:
        print(f"\n=== {name} ===")
        t0 = time.perf_counter()
        model.fit(tr_x, tr_y)
        print(f"training time: {time.perf_counter() - t0:.1f} s")
        print(f"validation: {scores(va_y, model.predict(va_x))}")
        te_pred = model.predict(te_x)
        print(f"test:       {scores(te_y, te_pred)}")
        confusion(te_y, te_pred)
        if isinstance(model, DistilBertClassifier):
            model.save(MODEL_DIR)
            print(f"saved to {MODEL_DIR.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
