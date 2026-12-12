"""Question-type classifiers: a TF-IDF + logistic regression baseline and a fine-tuned transformer encoder.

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


def macro_f1(gold: list[str], pred: list[str]) -> float:
    from sklearn.metrics import f1_score

    return float(f1_score(gold, pred, labels=list(TYPES), average="macro", zero_division=0))


class TransformerClassifier:
    """A pre-trained encoder (DistilBERT, bge-small, ...) fine-tuned for the 7 types.

    AdamW, linear warm-up over the first warmup_ratio of the steps, then linear decay.
    With validation data: measures validation macro-F1 after every epoch, keeps the weights of the best epoch,
    and stops after `patience` epochs without improvement. history holds the losses and F1 per epoch.
    """

    def __init__(self, model_name: str = "distilbert-base-uncased", epochs: int = 20, lr: float = 5e-5,
                 warmup_ratio: float = 0.1, patience: int = 5, batch_size: int = 16, max_length: int = 64,
                 seed: int = 42, device: str | None = None):
        import torch

        self.model_name, self.epochs, self.lr, self.warmup_ratio = model_name, epochs, lr, warmup_ratio
        self.patience, self.batch_size, self.max_length, self.seed = patience, batch_size, max_length, seed
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.tokenizer = self.model = None
        self.history: list[dict] = []
        self.best_epoch = 0

    def _encode(self, texts: list[str]):
        return self.tokenizer(texts, truncation=True, padding=True, max_length=self.max_length, return_tensors="pt")

    def _loss_and_preds(self, texts: list[str], labels: list[str]) -> tuple[float, list[str]]:
        import torch

        self.model.eval()
        total, preds = 0.0, []
        with torch.no_grad():
            for start in range(0, len(texts), 64):
                enc = {k: v.to(self.device) for k, v in self._encode(texts[start:start + 64]).items()}
                y = torch.tensor([TYPES.index(t) for t in labels[start:start + 64]], device=self.device)
                out = self.model(**enc, labels=y)
                total += out.loss.item() * len(y)
                preds += [TYPES[i] for i in out.logits.argmax(-1).tolist()]
        return total / len(texts), preds

    def fit(self, texts: list[str], labels: list[str], val_texts: list[str] | None = None,
            val_labels: list[str] | None = None) -> "TransformerClassifier":
        import torch
        from transformers import (AutoModelForSequenceClassification, AutoTokenizer,
                                  get_linear_schedule_with_warmup, set_seed)

        _check_labels(labels)
        set_seed(self.seed)  # same seed -> same head initialisation, batch order and dropout
        self.tokenizer = AutoTokenizer.from_pretrained(self.model_name)
        self.tokenizer.model_max_length = self.max_length  # saved with the tokenizer, so load() truncates the same way
        self.model = AutoModelForSequenceClassification.from_pretrained(
            self.model_name, num_labels=len(TYPES),
            id2label=dict(enumerate(TYPES)), label2id={t: i for i, t in enumerate(TYPES)},
            use_kernels=False).to(self.device)  # hub kernels: a network lookup on every train()/eval(), no gain here
        enc = self._encode(texts)
        y = torch.tensor([TYPES.index(label) for label in labels])
        n = len(texts)
        steps = self.epochs * -(-n // self.batch_size)
        opt = torch.optim.AdamW(self.model.parameters(), lr=self.lr)
        sched = get_linear_schedule_with_warmup(opt, int(self.warmup_ratio * steps), steps)
        gen = torch.Generator().manual_seed(self.seed)
        self.history, best_f1, best_state = [], -1.0, None
        for epoch in range(1, self.epochs + 1):
            self.model.train()
            order, total = torch.randperm(n, generator=gen), 0.0
            for start in range(0, n, self.batch_size):
                idx = order[start:start + self.batch_size]
                batch = {k: v[idx].to(self.device) for k, v in enc.items()}
                loss = self.model(**batch, labels=y[idx].to(self.device)).loss
                loss.backward()
                opt.step()
                sched.step()
                opt.zero_grad()
                total += loss.item() * len(idx)
            row = {"epoch": epoch, "train_loss": total / n}
            if val_texts:
                row["val_loss"], preds = self._loss_and_preds(val_texts, val_labels)
                row["val_f1"] = macro_f1(val_labels, preds)
                if row["val_f1"] > best_f1:  # ties keep the earlier epoch
                    best_f1, self.best_epoch = row["val_f1"], epoch
                    best_state = {k: v.detach().to("cpu", copy=True) for k, v in self.model.state_dict().items()}
            self.history.append(row)
            if val_texts and epoch - self.best_epoch >= self.patience:
                break
        if best_state is not None:
            self.model.load_state_dict(best_state)
        else:
            self.best_epoch = self.epochs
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
    def load(cls, path: Path | str, device: str | None = None) -> "TransformerClassifier":
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        clf = cls(model_name=str(path), device=device)
        clf.tokenizer = AutoTokenizer.from_pretrained(path)
        clf.max_length = clf.tokenizer.model_max_length
        clf.model = AutoModelForSequenceClassification.from_pretrained(path, use_kernels=False).to(clf.device)
        return clf


def load_classifier(name: str, train_csv: Path | str, model_dir: Path | str):
    """classify(question) -> type for the router; None for "rules" (the router's own exact-terms rule).

    tfidf: trained on all of train/query_types.csv when loaded (0.1 s; no hyperparameters to select).
    bge:   the fine-tuned encoder saved by scripts/train_query_classifier.py.
    """
    if name == "rules":
        return None
    if name == "tfidf":
        import csv

        with open(train_csv, encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))
        model = TfidfLogReg().fit([r["question"] for r in rows], [r["query_type"] for r in rows])
    elif name == "bge":
        if not (Path(model_dir) / "config.json").exists():
            raise FileNotFoundError(f"no model in {model_dir}: run scripts/train_query_classifier.py first")
        model = TransformerClassifier.load(model_dir)
        if model.model.config.model_type != "bert":  # bge-small is a BERT model; DistilBERT would be saved if it won
            raise ValueError(f"{model_dir} holds a {model.model.config.model_type} model, not bge-small")
    else:
        raise ValueError(f"classifier must be rules, tfidf or bge, not {name!r}")
    return lambda question: model.predict([question])[0]
