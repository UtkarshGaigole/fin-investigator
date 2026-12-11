"""Evaluate BM25 retrieval on eval/queries.csv, overall and per question type:
Recall@10 and MRR (first correct chunk), evidence recall@10 (share of a question's evidence pieces
found in the top 10, averaged) and Complete@10 (share of questions with every piece found).
Runs twice: query stop words kept, then removed (config option retrieval.bm25.remove_query_stopwords).

A chunk is correct for a question if it belongs to a gold document (accession in gold_evidence)
and contains a gold quote (case and whitespace ignored). Questions with no correct chunk in the
store (unanswerable ones, or a quote split across two chunks) are listed and left out of the scores.

Usage:  python scripts/eval_retrieval.py [k]        (default k = 10)
"""
from __future__ import annotations

import csv
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from investigator.config import load_config  # noqa: E402
from investigator.retrieval.bm25 import load_or_build  # noqa: E402
from investigator.store.metadata_store import MetadataStore  # noqa: E402

# Pieces of evidence are ';'-separated, but a quote may contain ';', so split only before an accession.
EVIDENCE_SPLIT = re.compile(r";\s*(?=\d{10}-\d{2}-\d{6}\|)")


def norm(text: str) -> str:
    """Compare text, not layout: tables are stored as 'Revenue | $115,844', quotes say 'Revenue $ 115,844'."""
    text = " ".join(text.lower().replace("|", " ").split())
    return text.replace("$ ", "$").replace(" %", "%")


def contains(text: str, quote: str) -> bool:
    """Quote found in text; '...' in a quote stands for left-out words, so its parts must appear in order."""
    parts = [p.strip() for p in norm(quote).split("...") if p.strip()]
    pos = 0
    for part in parts:
        pos = text.find(part, pos)
        if pos < 0:
            return False
        pos += len(part)
    return bool(parts)  # an empty quote matches nothing


def gold_chunks(store: MetadataStore, gold_evidence: str) -> list[set[int]]:
    """One set of correct chunk_ids per evidence piece (empty if no stored chunk contains the quote)."""
    pieces = []
    for piece in EVIDENCE_SPLIT.split(gold_evidence.strip()):
        parts = piece.split("|")
        if len(parts) < 3:
            continue
        accession, quote = parts[0].strip(), "|".join(parts[2:])
        pieces.append({cid for cid, text in store.conn.execute(
            "SELECT c.chunk_id, c.text FROM chunks c JOIN documents d USING (doc_id) WHERE d.accession = ?",
            (accession,)) if contains(norm(text), quote)})
    return pieces


def report(store: MetadataStore, index, k: int) -> None:
    """Per-question ranks, then the per-type table, for the index's current settings."""
    by_type: dict[str, list[tuple[float, ...]]] = defaultdict(list)  # (hit, reciprocal rank, evidence recall, complete)
    skipped = []
    print(f"{'id':6} {'type':14} {'gold':>4} {'rank':>5} {'evidence':>8}")
    with open(ROOT / "eval" / "queries.csv", encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            pieces = gold_chunks(store, row["gold_evidence"])
            missing = sum(1 for p in pieces if not p)
            pieces = [p for p in pieces if p]  # a piece no chunk contains cannot be retrieved: not counted
            if not pieces:
                skipped.append(row["id"])
                continue
            gold = set().union(*pieces)
            ranked = [cid for cid, _ in index.search(row["query"], k)]
            rank = next((i for i, cid in enumerate(ranked, 1) if cid in gold), None)
            found = sum(1 for p in pieces if p & set(ranked))
            by_type[row["query_type"]].append((1.0 if rank else 0.0, 1 / rank if rank else 0.0,
                                               found / len(pieces), float(found == len(pieces))))
            note = f"  ({missing} piece(s) not in any chunk)" if missing else ""
            print(f"{row['id']:6} {row['query_type']:14} {len(gold):4} {rank or '-':>5} "
                  f"{f'{found}/{len(pieces)}':>8}{note}")

    print(f"\n{'type':14} {'n':>3} {f'Recall@{k}':>10} {'MRR':>6} {f'EvRecall@{k}':>12} {f'Complete@{k}':>12}")
    everything = [r for rows in by_type.values() for r in rows]
    for name, rows in sorted(by_type.items()) + [("ALL", everything)]:
        if rows:
            means = [sum(col) / len(rows) for col in zip(*rows)]
            print(f"{name:14} {len(rows):3} {means[0]:10.3f} {means[1]:6.3f} {means[2]:12.3f} {means[3]:12.3f}")
    if skipped:
        print(f"\nNo correct chunk found (left out): {', '.join(skipped)}")


def main() -> None:
    k = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    sys.stdout.reconfigure(encoding="utf-8")
    cfg = load_config()
    store = MetadataStore(cfg["paths"]["database"])
    bm = cfg["retrieval"]["bm25"]
    index = load_or_build(store, cfg["paths"]["bm25_index"], bm["k1"], bm["b"])
    # Both settings, whatever the config says: this is the stop-word experiment.
    for remove in (False, True):
        index.remove_query_stopwords = remove
        print(f"\n=== BM25 k1={bm['k1']} b={bm['b']}, remove_query_stopwords={str(remove).lower()}, "
              f"{len(index)} chunks ===\n")
        report(store, index, k)
    store.close()


if __name__ == "__main__":
    main()
