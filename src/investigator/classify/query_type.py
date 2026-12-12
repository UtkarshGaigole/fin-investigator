"""Question-type classifiers: a TF-IDF + logistic regression baseline and a fine-tuned DistilBERT.

Both have fit(texts, labels) and predict(texts) -> list of type names, always one of TYPES.
"""
from __future__ import annotations

from pathlib import Path

TYPES = ("exact", "semantic", "temporal", "relational", "multi_hop", "contradiction", "unanswerable")


def _check_labels(labels: list[str]) -> None:
    unknown = set(labels) - set(TYPES)
    if unknown:
        raise ValueError(f"unknown question types: {sorted(unknown)}")


class TfidfLogReg:
    """Baseline: TF-IDF word features (scikit-learn defaults) + logistic regression."""

    def __init__(self, seed: int = 42):
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import make_pipeline

        self.pipe = make_pipeline(TfidfVectorizer(), LogisticRegression(max_iter=1000, random_state=seed))

    def fit(self, texts: list[str], labels: list[str]) -> "TfidfLogReg":
        _check_labels(labels)
        self.pipe.fit(texts, labels)
        return self

    def predict(self, texts: list[str]) -> list[str]:
        return [str(p) for p in self.pipe.predict(texts)]


class DistilBertClassifier:
    """distilbert-base-uncased fine-tuned for the 7 types: AdamW, linear decay, no warm-up (Trainer's defaults)."""

    def __init__(self, model_name: str = "distilbert-base-uncased", epochs: int = 4, lr: float = 2e-5,
                 batch_size: int = 16, max_length: int = 64, seed: int = 42, device: str | None = None):
        import torch

        self.model_name, self.epochs, self.lr = model_name, epochs, lr
        self.batch_size, self.max_length, self.seed = batch_size, max_length, seed
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.tokenizer = self.model = None

    def _encode(self, texts: list[str]):
        return self.tokenizer(texts, truncation=True, padding=True, max_length=self.max_length, return_tensors="pt")

    def fit(self, texts: list[str], labels: list[str]) -> "DistilBertClassifier":
        import torch
        from transformers import (AutoModelForSequenceClassification, AutoTokenizer,
                                  get_linear_schedule_with_warmup, set_seed)

        _check_labels(labels)
        set_seed(self.seed)  # same seed -> same head initialisation, batch order and dropout
        self.tokenizer = AutoTokenizer.from_pretrained(self.model_name)
        self.model = AutoModelForSequenceClassification.from_pretrained(
            self.model_name, num_labels=len(TYPES),
            id2label=dict(enumerate(TYPES)), label2id={t: i for i, t in enumerate(TYPES)}).to(self.device)
        enc = self._encode(texts)
        y = torch.tensor([TYPES.index(label) for label in labels])
        n = len(texts)
        steps = self.epochs * -(-n // self.batch_size)
        opt = torch.optim.AdamW(self.model.parameters(), lr=self.lr)
        sched = get_linear_schedule_with_warmup(opt, 0, steps)
        gen = torch.Generator().manual_seed(self.seed)
        self.model.train()
        for _ in range(self.epochs):
            order = torch.randperm(n, generator=gen)
            for start in range(0, n, self.batch_size):
                idx = order[start:start + self.batch_size]
                batch = {k: v[idx].to(self.device) for k, v in enc.items()}
                loss = self.model(**batch, labels=y[idx].to(self.device)).loss
                loss.backward()
                opt.step()
                sched.step()
                opt.zero_grad()
        return self

    def predict(self, texts: list[str]) -> list[str]:
        import torch

        self.model.eval()
        out: list[str] = []
        with torch.no_grad():
            for start in range(0, len(texts), 64):
                enc = self._encode(texts[start:start + 64])
                logits = self.model(**{k: v.to(self.device) for k, v in enc.items()}).logits
                out += [TYPES[i] for i in logits.argmax(-1).tolist()]
        return out

    def save(self, path: Path | str) -> None:
        self.model.save_pretrained(path)
        self.tokenizer.save_pretrained(path)

    @classmethod
    def load(cls, path: Path | str, device: str | None = None) -> "DistilBertClassifier":
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        clf = cls(model_name=str(path), device=device)
        clf.tokenizer = AutoTokenizer.from_pretrained(path)
        clf.model = AutoModelForSequenceClassification.from_pretrained(path).to(clf.device)
        return clf
