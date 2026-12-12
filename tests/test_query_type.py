"""Tests for the question-type classifiers (src/investigator/classify/query_type.py)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from investigator.classify.query_type import TYPES, TfidfLogReg, TransformerClassifier, macro_f1  # noqa: E402

TINY = [
    ("What does Item 1A Risk Factors say about suppliers?", "exact"),
    ("What does Note 5 say about leases?", "exact"),
    ("How does the company describe its culture?", "semantic"),
    ("How does Intel explain its strategy?", "semantic"),
    ("What was Apple's revenue in fiscal 2025?", "temporal"),
    ("How did AMD's gross margin change from 2024 to 2025?", "temporal"),
    ("Who are NVIDIA's main suppliers?", "relational"),
    ("Which companies partner with Microsoft?", "relational"),
    ("Combine the 10-K and the press release: did R&D grow faster than revenue?", "multi_hop"),
    ("Using two quarters, how did the cash position and debt evolve together?", "multi_hop"),
    ("Does the press release revenue agree with the 10-Q?", "contradiction"),
    ("Was the 2024 figure changed in the 2025 filing?", "contradiction"),
    ("What will Apple's revenue be in 2030?", "unanswerable"),
    ("What is Tesla's market share?", "unanswerable"),
]
TEXTS, LABELS = [t for t, _ in TINY], [label for _, label in TINY]
NEW = ["What does Item 7 say?", "Who supplies AMD?", "Revenue in 2031?", "", "x " * 200]


def test_tfidf_trains_and_predicts_only_known_types():
    preds = TfidfLogReg().fit(TEXTS, LABELS).predict(NEW)
    assert len(preds) == len(NEW) and set(preds) <= set(TYPES)


def test_unknown_label_is_rejected():
    with pytest.raises(ValueError):
        TfidfLogReg().fit(TEXTS, LABELS[:-1] + ["other"])


def test_distilbert_trains_predicts_known_types_and_reloads(tmp_path):
    pytest.importorskip("transformers")
    clf = TransformerClassifier(epochs=1, batch_size=4, max_length=16)
    try:
        clf.fit(TEXTS, LABELS)
    except OSError as e:  # first run with no internet: the model cannot be downloaded
        pytest.skip(f"distilbert-base-uncased not available offline: {e}")
    preds = clf.predict(NEW)  # includes an empty and an over-long question
    assert len(preds) == len(NEW) and set(preds) <= set(TYPES)
    clf.save(tmp_path)
    assert TransformerClassifier.load(tmp_path).predict(NEW) == preds


def test_keeps_best_epoch_and_stops_early():
    pytest.importorskip("transformers")
    clf = TransformerClassifier(model_name="BAAI/bge-small-en-v1.5", epochs=8, patience=2, batch_size=4,
                                max_length=16, lr=1e-3)
    try:
        clf.fit(TEXTS, LABELS, TEXTS[::2], LABELS[::2])
    except OSError as e:
        pytest.skip(f"bge-small not available offline: {e}")
    f1s = [h["val_f1"] for h in clf.history]
    assert clf.best_epoch == f1s.index(max(f1s)) + 1          # first epoch with the top score
    assert len(f1s) == 8 or len(f1s) - clf.best_epoch == 2   # ran out of epochs, or stopped after 2 without gain
    assert macro_f1(LABELS[::2], clf.predict(TEXTS[::2])) == pytest.approx(max(f1s))  # best weights restored
