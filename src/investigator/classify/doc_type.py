"""Automatic document classification (requirement A2): TF-IDF + logistic regression on chunks, majority vote.

Labels come from the stored metadata (label_from_metadata): 10-K, 10-Q, press release (8-K EX-99.1),
annual report (investor-site PDFs) and other (10-K/A, and Microsoft's 8-K recast of its 10-K). Apple's PDF is
"10-K as filed (PDF copy from investor site)": its text is the 10-K, so it is labelled 10-K.

Every chunk gets its document's label for training; at prediction each chunk is classified and the
document's type is the majority vote of its chunks (a tie goes to the tied class with the highest summed
probability). Class weights are balanced: a 10-K has ~170 chunks, a press release ~9.

Evaluation splits by company (leave_one_company_out): chunks of one document, and of one company, are never
in both training and test, so the model cannot recognise a filing by its company's wording.
At ingestion the predicted type fills documents.doc_class; for an uploaded file without metadata it is the
only type the system has.
"""
from __future__ import annotations

import pickle
from collections import Counter, defaultdict
from pathlib import Path

CLASSES = ("10-K", "10-Q", "press release", "annual report", "other")


def label_from_metadata(form_type: str | None, doc_type: str | None) -> str | None:
    """The training label of a stored document; None if it has no usable metadata (e.g. XBRL facts)."""
    doc_type = doc_type or ""
    if form_type in ("10-K", "10-Q"):
        return form_type
    if form_type == "8-K":
        return "press release" if "press release" in doc_type else "other"
    if form_type == "annual report PDF":
        if doc_type.startswith("8-K"):  # Microsoft's recast of its 10-K, filed as an 8-K
            return "other"
        return "10-K" if doc_type.startswith("10-K as filed") else "annual report"
    return "other" if form_type else None  # 10-K/A and anything else with a form


def majority_vote(chunk_labels: list[str], prob_sums: dict[str, float] | None = None) -> str:
    """Most frequent chunk label; a tie goes to the tied label with the highest summed probability
    (or, without probabilities, the one first in CLASSES)."""
    counts = Counter(chunk_labels)
    top = max(counts.values())
    tied = [c for c in counts if counts[c] == top]
    if prob_sums:
        return max(tied, key=lambda c: prob_sums.get(c, 0.0))
    return min(tied, key=lambda c: CLASSES.index(c) if c in CLASSES else len(CLASSES))


def leave_one_company_out(rows: list[dict]):
    """Yield (held-out ticker, training rows, test rows); rows are chunks with 'ticker' and 'doc_id'."""
    for ticker in sorted({r["ticker"] for r in rows}):
        train = [r for r in rows if r["ticker"] != ticker]
        test = [r for r in rows if r["ticker"] == ticker]
        yield ticker, train, test


class DocTypeClassifier:
    def __init__(self, seed: int = 42):
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import make_pipeline

        self.pipe = make_pipeline(TfidfVectorizer(sublinear_tf=True),
                                  LogisticRegression(max_iter=2000, class_weight="balanced", random_state=seed))

    def fit(self, texts: list[str], labels: list[str]) -> "DocTypeClassifier":
        unknown = set(labels) - set(CLASSES)
        if unknown:
            raise ValueError(f"unknown document types: {sorted(unknown)}")
        self.pipe.fit(texts, labels)
        return self

    def predict_chunks(self, texts: list[str]) -> tuple[list[str], list[dict[str, float]]]:
        probs = self.pipe.predict_proba(texts)
        classes = list(self.pipe.classes_)
        return ([classes[row.argmax()] for row in probs],
                [dict(zip(classes, map(float, row))) for row in probs])

    def predict_document(self, chunk_texts: list[str]) -> str:
        labels, probs = self.predict_chunks(chunk_texts)
        sums: dict[str, float] = defaultdict(float)
        for p in probs:
            for c, v in p.items():
                sums[c] += v
        return majority_vote(labels, sums)

    def save(self, path: Path | str) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "wb") as fh:
            pickle.dump(self, fh)

    @staticmethod
    def load(path: Path | str) -> "DocTypeClassifier | None":
        """The saved model, or None if it has not been trained yet. Only load files this project wrote:
        unpickling runs code."""
        if not Path(path).exists():
            return None
        with open(path, "rb") as fh:
            return pickle.load(fh)
