"""Step 1: sample source passages for writing the question-type training questions (see train/README.md).

Randomly samples about 300 chunks from the store, spread evenly over the 5 companies and the 4 document
types, and saves them to train/sampled_passages.jsonl. Reproducible: fixed seed, candidates sorted by
chunk_id before sampling.

Never sampled:
- evaluation evidence: every chunk a gold_evidence quote in eval/queries.csv matches (strict: the listed
  filing; lenient: any document of the same company), and every chunk judged "yes" in eval/pooled_judgments.csv.
  The matching is the evaluation's own (scripts/eval_retrieval.py), so "evidence" means the same thing in both.
- mostly boilerplate: forward-looking-statement disclaimers, trademark notices, tables of contents,
  cover pages and exhibit lists (rough keyword counts, see is_boilerplate).

Usage:  python train/sample_passages.py [n]     (default n = 300)
"""
from __future__ import annotations

import csv
import json
import random
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from eval_retrieval import GOLD_SQL, gold_chunks, judged_chunk_ids  # noqa: E402
from investigator.config import load_config  # noqa: E402
from investigator.store.metadata_store import MetadataStore  # noqa: E402

SEED = 42
TICKERS = ["AAPL", "AMD", "INTC", "MSFT", "NVDA"]
# form_type in the store -> document type used in the training data (8-Ks are stored as their EX-99.1 press release)
DOC_TYPES = {"10-K": "10-K", "10-Q": "10-Q", "8-K": "press release", "annual report PDF": "annual report PDF"}

# Boilerplate markers and how many hits make a chunk "mostly boilerplate". One hit is common in real
# content ("Table of Contents" page headers, a single cross-reference), so each needs several.
BOILERPLATE = [
    (re.compile(r"forward-looking", re.I), 2),
    (re.compile(r"safe harbor", re.I), 1),
    (re.compile(r"trademark", re.I), 2),
    (re.compile(r"\bItem\s+\d+[A-C]?\b", re.I), 5),   # table of contents / cross-reference index
    (re.compile(r"[☐☒]"), 2),                          # cover-page check boxes
    (re.compile(r"\bexhibit\b|certification", re.I), 3),  # exhibit index
]
MIN_WORDS = 40


def is_boilerplate(text: str) -> bool:
    return len(text.split()) < MIN_WORDS or any(len(rx.findall(text)) >= n for rx, n in BOILERPLATE)


def eval_evidence_chunks(store: MetadataStore, queries: Path, judgments: Path) -> set[int]:
    """chunk_ids that are evidence for any evaluation question (gold quotes, strict and lenient, + judged yes)."""
    ids: set[int] = set()
    with open(queries, encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            for scoring in GOLD_SQL:
                for piece in gold_chunks(store, row["gold_evidence"], scoring):
                    ids |= piece
    if judgments.exists():
        with open(judgments, encoding="utf-8", newline="") as fh:
            for j in csv.DictReader(fh):
                if j["relevant"].strip().lower() == "yes":
                    ids |= judged_chunk_ids(store, j)
    return ids


def sample(store: MetadataStore, excluded: set[int], n: int, seed: int = SEED) -> tuple[list[dict], dict]:
    """Stratified sample: n / (companies x doc types) per stratum; a stratum with too few chunks gives all
    it has and the shortfall goes to the others, round-robin. Returns the passages and skip counts."""
    strata: dict[tuple[str, str], list[dict]] = defaultdict(list)
    skipped = {"eval_evidence": 0, "boilerplate": 0}
    for cid, text, section, ticker, form, acc, src in store.conn.execute(
            "SELECT c.chunk_id, c.text, c.section, d.ticker, d.form_type, d.accession, d.source_path "
            "FROM chunks c JOIN documents d USING (doc_id) ORDER BY c.chunk_id"):
        if ticker not in TICKERS or form not in DOC_TYPES:
            continue
        if cid in excluded:
            skipped["eval_evidence"] += 1
            continue
        if is_boilerplate(text):
            skipped["boilerplate"] += 1
            continue
        strata[(ticker, DOC_TYPES[form])].append({
            "chunk_id": cid, "accession_or_file": acc or Path(src).name, "ticker": ticker,
            "doc_type": DOC_TYPES[form], "section": section, "text": text})
    rng = random.Random(seed)
    for key in sorted(strata):  # shuffle each stratum once, in a fixed order
        rng.shuffle(strata[key])
    keys = sorted(strata)
    picked: list[dict] = []
    pos = dict.fromkeys(keys, 0)
    while len(picked) < n and any(pos[k] < len(strata[k]) for k in keys):
        for k in keys:  # round-robin = even spread; empty strata simply drop out
            if len(picked) < n and pos[k] < len(strata[k]):
                picked.append(strata[k][pos[k]])
                pos[k] += 1
    return sorted(picked, key=lambda p: p["chunk_id"]), skipped


def main() -> None:
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 300
    sys.stdout.reconfigure(encoding="utf-8")
    cfg = load_config()
    store = MetadataStore(cfg["paths"]["database"])
    excluded = eval_evidence_chunks(store, ROOT / "eval" / "queries.csv", ROOT / "eval" / "pooled_judgments.csv")
    passages, skipped = sample(store, excluded, n)
    store.close()
    out = ROOT / "train" / "sampled_passages.jsonl"
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        for p in passages:
            fh.write(json.dumps(p, ensure_ascii=False) + "\n")
    per = defaultdict(int)
    for p in passages:
        per[(p["ticker"], p["doc_type"])] += 1
    print(f"Evaluation evidence chunks: {len(excluded)}; excluded from sampling: {skipped['eval_evidence']}")
    print(f"Skipped as boilerplate: {skipped['boilerplate']}")
    print(f"Sampled {len(passages)} passages (seed {SEED}) -> {out.relative_to(ROOT)}")
    for t in TICKERS:
        print(f"  {t:5} " + "  ".join(f"{d}: {per[(t, d)]}" for d in DOC_TYPES.values()))


if __name__ == "__main__":
    main()
