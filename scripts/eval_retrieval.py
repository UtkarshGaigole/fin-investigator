"""Evaluate BM25 retrieval on eval/queries.csv, overall and per question type:
Recall@10 and MRR (first correct chunk), evidence recall@10 (share of a question's evidence pieces
found in the top 10, averaged) and Complete@10 (share of questions with every piece found).
Runs twice: query stop words kept, then removed (config option retrieval.bm25.remove_query_stopwords).

A chunk is correct for a question if it belongs to a gold document (accession in gold_evidence)
and contains a gold quote (case and whitespace ignored). Questions with no correct chunk in the
store (unanswerable ones, or a quote split across two chunks) are listed and left out of the scores.

Then dense retrieval (retrieval.dense in the config), RRF of both, and the rule-based router.
Prints build and question-answering times.

Every method gets two tables: strict (gold = the listed filing) and lenient (any document of the same company).

Usage:  python scripts/eval_retrieval.py [k] [--rebuild] [--cpu]
  k          results per question (default 10)
  --rebuild  delete the saved indexes first, to time a build from scratch (all chunks encoded)
  --cpu      dense model on the CPU even if a GPU is available
"""
from __future__ import annotations

import csv
import re
import sys
import time
from collections import defaultdict
from types import SimpleNamespace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from investigator.config import load_config  # noqa: E402
from investigator.retrieval import bm25, dense  # noqa: E402
from investigator.retrieval.fusion import rrf  # noqa: E402
from investigator.retrieval.router import Router, routed_search  # noqa: E402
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


# strict: the listed filing only. lenient: any document of the same company (e.g. the quote also sits in the
# 10-Q or the press release); fairer when the same text is filed twice.
GOLD_SQL = {
    "strict": "SELECT c.chunk_id, c.text FROM chunks c JOIN documents d USING (doc_id) WHERE d.accession = ?",
    "lenient": "SELECT c.chunk_id, c.text FROM chunks c JOIN documents d USING (doc_id) "
               "WHERE d.ticker IN (SELECT ticker FROM documents WHERE accession = ?)",
}


def gold_chunks(store: MetadataStore, gold_evidence: str, scoring: str = "strict") -> list[set[int]]:
    """One set of correct chunk_ids per evidence piece (empty if no stored chunk contains the quote)."""
    pieces = []
    for piece in EVIDENCE_SPLIT.split(gold_evidence.strip()):
        parts = piece.split("|")
        if len(parts) < 3:
            continue
        accession, quote = parts[0].strip(), "|".join(parts[2:])
        pieces.append({cid for cid, text in store.conn.execute(GOLD_SQL[scoring], (accession,))
                       if contains(norm(text), quote)})
    return pieces


def load_questions(store: MetadataStore) -> list[dict]:
    """The eval questions with their gold chunks under both scorings (computed once, used by every method)."""
    with open(ROOT / "eval" / "queries.csv", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    for row in rows:
        for scoring in GOLD_SQL:
            row[scoring] = gold_chunks(store, row["gold_evidence"], scoring)
    return rows


def score(pieces: list[set[int]], ranked: list[int]) -> tuple[str, tuple[float, ...] | None]:
    """Display text and (hit, reciprocal rank, evidence recall, complete) for one question; None if no gold."""
    missing = sum(1 for p in pieces if not p)
    pieces = [p for p in pieces if p]  # a piece no chunk contains cannot be retrieved: not counted
    if not pieces:
        return f"{'-':>5} {'no gold':>8}", None
    gold = set().union(*pieces)
    rank = next((i for i, cid in enumerate(ranked, 1) if cid in gold), None)
    found = sum(1 for p in pieces if p & set(ranked))
    text = f"{rank or '-':>5} {f'{found}/{len(pieces)}':>8}{'*' if missing else ' '}"
    return text, (1.0 if rank else 0.0, 1 / rank if rank else 0.0, found / len(pieces), float(found == len(pieces)))


def report(index, questions: list[dict], k: int) -> None:
    """Per-question ranks (strict and lenient), then one per-type table for each scoring."""
    by_type = {scoring: defaultdict(list) for scoring in GOLD_SQL}
    search_time = 0.0
    print(f"{'id':6} {'type':14} {'strict rank/evidence':>21} {'lenient rank/evidence':>22}")
    for row in questions:
        t0 = time.perf_counter()
        ranked = [cid for cid, _ in index.search(row["query"], k)]
        search_time += time.perf_counter() - t0
        cells = []
        for scoring in GOLD_SQL:
            text, result = score(row[scoring], ranked)
            cells.append(text)
            if result:
                by_type[scoring][row["query_type"]].append(result)
        print(f"{row['id']:6} {row['query_type']:14} {cells[0]:>21} {cells[1]:>22}")
    print("(* = some evidence piece is in no stored chunk and is not counted; 'no gold' = question left out)")

    for scoring, groups in by_type.items():
        print(f"\n[{scoring}] {'type':14} {'n':>3} {f'Recall@{k}':>10} {'MRR':>6} {f'EvRecall@{k}':>12} {f'Complete@{k}':>12}")
        everything = [r for rows in groups.values() for r in rows]
        for name, rows in sorted(groups.items()) + [("ALL", everything)]:
            if rows:
                means = [sum(col) / len(rows) for col in zip(*rows)]
                print(f"{'':{len(scoring) + 3}}{name:14} {len(rows):3} {means[0]:10.3f} {means[1]:6.3f} "
                      f"{means[2]:12.3f} {means[3]:12.3f}")
    n = len(questions)
    print(f"\nAnswering {n} questions: {search_time:.2f}s ({1000 * search_time / n:.1f} ms per question)")


def main() -> None:
    args = sys.argv[1:]
    rebuild = "--rebuild" in args  # time a build from scratch instead of loading the saved indexes
    device = "cpu" if "--cpu" in args else None  # None = GPU if available
    k = int(next((a for a in args if a.isdigit()), 10))
    sys.stdout.reconfigure(encoding="utf-8")
    cfg = load_config()
    store = MetadataStore(cfg["paths"]["database"])
    bm, dn = cfg["retrieval"]["bm25"], cfg["retrieval"]["dense"]
    if rebuild:
        cfg["paths"]["bm25_index"].unlink(missing_ok=True)
        cfg["paths"]["dense_index"].unlink(missing_ok=True)
    questions = load_questions(store)

    t0 = time.perf_counter()
    index = bm25.load_or_build(store, cfg["paths"]["bm25_index"], bm["k1"], bm["b"])
    bm25_time = time.perf_counter() - t0
    # Both settings, whatever the config says: this is the stop-word experiment.
    for remove in (False, True):
        index.remove_query_stopwords = remove
        print(f"\n=== BM25 k1={bm['k1']} b={bm['b']}, remove_query_stopwords={str(remove).lower()}, "
              f"{len(index)} chunks ===")
        print(f"Index {'built' if rebuild else 'loaded/updated'} in {bm25_time:.2f}s\n")
        report(index, questions, k)

    t0 = time.perf_counter()
    dindex, encoded, encode_time = dense.load_or_build(store, cfg["paths"]["dense_index"], dn["model"],
                                                       dn["query_prefix"], dn["batch_size"], device)
    dense_time = time.perf_counter() - t0
    for _ in range(3):  # first GPU calls pay CUDA start-up and clock ramp-up; keep that out of the timing
        dindex.encode_query("warm-up")
    texts = [t for (t,) in store.conn.execute("SELECT text FROM chunks")]
    truncated = dindex.count_truncated(texts)
    print(f"\n=== Dense {dn['model']} on {dindex.device}, exact search, {len(dindex)} chunks ===")
    if encoded:
        print(f"Encoded {encoded} chunks in {encode_time:.1f}s on {dindex.device} "
              f"({encoded / encode_time:.0f} chunks/s); model load + rest {dense_time - encode_time:.1f}s")
    else:
        print(f"Loaded saved embeddings + model in {dense_time:.1f}s (0 encoded; --rebuild times a full encode)")
    print(f"Chunks over the {dindex.model.max_seq_length}-token limit (end cut off): "
          f"{truncated} of {len(texts)} ({100 * truncated / len(texts):.1f}%)\n")
    report(dindex, questions, k)

    # Hybrid methods reuse both indexes; BM25 goes back to the config's stop-word setting.
    index.remove_query_stopwords = bm["remove_query_stopwords"]
    fu, rc = cfg["retrieval"]["fusion"], cfg["retrieval"]["router"]
    n_cand, rrf_k = fu["candidates"], fu["rrf_k"]

    def rrf_search(query: str, k: int, allowed=None):
        lists = [[cid for cid, _ in ix.search(query, n_cand)] for ix in (index, dindex)]
        return rrf(lists, rrf_k)[:k]

    print(f"\n=== RRF (BM25 + dense), k={rrf_k}, top {n_cand} from each ===\n")
    report(SimpleNamespace(search=rrf_search), questions, k)

    router = Router(store, cfg["corpus"]["companies"], rc["exact_weights"], rc["default_weights"])
    indexes = {"bm25": index, "dense": dindex}
    print(f"\n=== Router (rules -> weighted RRF + company/date filters) ===\n")
    for row in questions:
        print(f"{row['id']:6} {router.route(row['query']).describe()}")
    print()
    report(SimpleNamespace(search=lambda q, k: routed_search(router, indexes, q, k, n_cand, rrf_k)[0]), questions, k)
    store.close()


if __name__ == "__main__":
    main()
