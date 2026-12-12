"""Train the question-type classifiers and report validation and test scores over 3 seeds.

    python scripts/train_query_classifier.py

Training data: train/query_types.csv, 20% split off as validation (stratified by type, seed 42).
eval/queries.csv is the test set only: never used for training, tuning or choosing a model.
Models: TF-IDF + logistic regression (baseline), and two fine-tuned encoders (DistilBERT, bge-small): up to
20 epochs, lr 5e-5 with 10% warm-up, best epoch by validation macro-F1 (early stopping).
The encoder and seed with the best validation macro-F1 is saved to models/query_type/.
"""
from __future__ import annotations

import csv
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from sklearn.metrics import accuracy_score  # noqa: E402
from sklearn.model_selection import train_test_split  # noqa: E402

from investigator.classify.query_type import TYPES, TfidfLogReg, TransformerClassifier, macro_f1  # noqa: E402

SPLIT_SEED = 42
SEEDS = (42, 43, 44)
ENCODERS = {"DistilBERT": "distilbert-base-uncased", "bge-small": "BAAI/bge-small-en-v1.5"}
MODEL_DIR = ROOT / "models" / "query_type"


def read(path: Path, text_col: str) -> tuple[list[str], list[str]]:
    with open(path, encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    return [r[text_col] for r in rows], [r["query_type"] for r in rows]


def spread(values: list[float]) -> str:
    sd = statistics.stdev(values) if len(values) > 1 else 0.0
    return f"{statistics.mean(values):.3f} ± {sd:.3f} [{min(values):.3f}–{max(values):.3f}]"


def confusion(gold: list[str], pred: list[str]) -> None:
    print("  true \\ predicted  " + " ".join(f"{t[:6]:>6}" for t in TYPES))
    for t in TYPES:
        row = [sum(g == t and p == q for g, p in zip(gold, pred)) for q in TYPES]
        print(f"  {t:<17} " + " ".join(f"{c:>6}" for c in row))


def main() -> None:
    texts, labels = read(ROOT / "train" / "query_types.csv", "question")
    tr_x, va_x, tr_y, va_y = train_test_split(texts, labels, test_size=0.2, stratify=labels, random_state=SPLIT_SEED)
    te_x, te_y = read(ROOT / "eval" / "queries.csv", "query")
    print(f"train {len(tr_x)}  validation {len(va_x)}  test {len(te_x)} (eval/queries.csv, test only)")

    models = {"TF-IDF + logistic regression": lambda seed: TfidfLogReg(seed=seed)}
    models |= {name: (lambda seed, m=m: TransformerClassifier(model_name=m, seed=seed)) for name, m in ENCODERS.items()}
    best_encoder = None  # (val F1, name, seed, model) over all encoder runs
    for name, make in models.items():
        print(f"\n=== {name} ===")
        runs = []
        for seed in SEEDS:
            model = make(seed)
            t0 = time.perf_counter()
            if isinstance(model, TransformerClassifier):
                model.fit(tr_x, tr_y, va_x, va_y)
            else:
                model.fit(tr_x, tr_y)
            seconds = time.perf_counter() - t0
            va_pred, te_pred = model.predict(va_x), model.predict(te_x)
            run = {"seed": seed, "seconds": seconds, "te_pred": te_pred,
                   "va_acc": accuracy_score(va_y, va_pred), "va_f1": macro_f1(va_y, va_pred),
                   "te_acc": accuracy_score(te_y, te_pred), "te_f1": macro_f1(te_y, te_pred)}
            runs.append(run)
            print(f"seed {seed}: training {seconds:.1f} s  val acc {run['va_acc']:.3f} F1 {run['va_f1']:.3f}  "
                  f"test acc {run['te_acc']:.3f} F1 {run['te_f1']:.3f}")
            if isinstance(model, TransformerClassifier):
                print("  epoch  train loss  val loss  val F1")
                for h in model.history:
                    mark = "  <- kept" if h["epoch"] == model.best_epoch else ""
                    print(f"  {h['epoch']:>5}  {h['train_loss']:>10.4f}  {h['val_loss']:>8.4f}  {h['val_f1']:.3f}{mark}")
                if best_encoder is None or run["va_f1"] > best_encoder[0]:
                    best_encoder = (run["va_f1"], name, seed, model)
        print(f"-- {name}, mean ± sd [min–max] over seeds {SEEDS}:")
        for key, label in [("seconds", "training s"), ("va_acc", "val accuracy"), ("va_f1", "val macro-F1"),
                           ("te_acc", "test accuracy"), ("te_f1", "test macro-F1")]:
            print(f"   {label:<14} {spread([r[key] for r in runs])}")
        top = max(runs, key=lambda r: r["va_f1"])  # first seed wins ties
        print(f"   test confusion table, seed {top['seed']} (best validation F1):")
        confusion(te_y, top["te_pred"])

    f1, name, seed, model = best_encoder
    model.save(MODEL_DIR)
    print(f"\nsaved {name}, seed {seed}, epoch {model.best_epoch} (val macro-F1 {f1:.3f}) to {MODEL_DIR.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
