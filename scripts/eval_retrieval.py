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
Hand judgments (eval/pooled_judgments.csv) refine both: every evidence piece is required, and any one of its
alternatives is enough; a chunk judged yes is an alternative for the piece of the same company, a chunk judged
no never counts.

Usage:  python scripts/eval_retrieval.py [k] [--rebuild] [--cpu] [--verified-only]
  k                results per question (default 10)
  --rebuild        delete the saved indexes first, to time a build from scratch (all chunks encoded)
  --cpu            dense model on the CPU even if a GPU is available
  --verified-only  sensitivity check: use only judgment rows with verified = yes (the official default uses all
                   rows); saved as eval/results/retrieval_verified_only.txt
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
from investigator.retrieval.fusion import fused_search  # noqa: E402
from investigator.retrieval.router import build_router, routed_search  # noqa: E402
from investigator.retrieval.multistep import decompose, multistep_search  # noqa: E402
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


def evidence_pieces(gold_evidence: str) -> list[tuple[str, str]]:
    """(accession, quote) per evidence piece."""
    pieces = []
    for piece in EVIDENCE_SPLIT.split(gold_evidence.strip()):
        parts = piece.split("|")
        if len(parts) >= 3:
            pieces.append((parts[0].strip(), "|".join(parts[2:])))
    return pieces


def gold_chunks(store: MetadataStore, gold_evidence: str, scoring: str = "strict") -> list[set[int]]:
    """One set of correct chunk_ids per evidence piece (empty if no stored chunk contains the quote)."""
    return [{cid for cid, text in store.conn.execute(GOLD_SQL[scoring], (accession,)) if contains(norm(text), quote)}
            for accession, quote in evidence_pieces(gold_evidence)]


def judged_chunk_ids(store: MetadataStore, j: dict) -> set[int]:
    """The chunk(s) a judgment row is about. Chunk ids change when documents are re-chunked or re-ingested,
    so the stored chunk_id is used only while that chunk still holds the row's quote; otherwise every chunk of
    the same document (accession_or_file) that contains the quote (with overlap, a quote can sit in two)."""
    cid, quote, source = int(j["chunk_id"]), j.get("quote") or "", j.get("accession_or_file") or ""
    row = store.conn.execute("SELECT text FROM chunks WHERE chunk_id = ?", (cid,)).fetchone()
    if row and (not quote or contains(norm(row[0]), quote)):
        return {cid}
    if not quote:
        return set()
    doc_ids = [d for d, acc, src in store.conn.execute("SELECT doc_id, accession, source_path FROM documents")
               if source in (acc, Path(src).name)]
    return {c for d in doc_ids for c, text in store.conn.execute("SELECT chunk_id, text FROM chunks WHERE doc_id = ?", (d,))
            if contains(norm(text), quote)}


def apply_judgments(store: MetadataStore, rows: list[dict], path: Path, verified_only: bool = False) -> int:
    """Fold the hand judgments (eval/pooled_judgments.csv) into every piece's set of alternatives.

    Each evidence piece stays required; any one of its alternatives in the top k finds it. A chunk judged
    'yes' becomes an alternative of the piece from the same company; a chunk judged 'no' is removed even if it
    contains the quote (e.g. the same text in a 10-Q when the question asks for the latest 10-K).
    If a question has several pieces from that company, the row's 'piece' column (1 = first piece in
    gold_evidence) must say which one, else this stops: one chunk must not complete several required pieces.
    Judged chunks are found again by their quote after re-chunking (judged_chunk_ids).
    verified_only: skip rows whose 'verified' column is not 'yes' (sensitivity check; default: all rows).
    Returns how many judgment rows were used.
    """
    if not path.exists():
        return 0
    judged: dict[str, dict[int, tuple[bool, int | None]]] = defaultdict(dict)  # query -> chunk -> (yes?, piece)
    used = 0
    with open(path, encoding="utf-8", newline="") as fh:
        for j in csv.DictReader(fh):
            if verified_only and (j.get("verified") or "").strip().lower() != "yes":
                continue
            chunk_ids = judged_chunk_ids(store, j)
            if not chunk_ids:
                print(f"WARNING {j['query_id']}: judged chunk {j['chunk_id']} not found, not even by its quote; ignored")
                continue
            used += 1
            new = (j["relevant"].strip().lower() == "yes", int(j["piece"]) if (j.get("piece") or "").strip() else None)
            for c in chunk_ids:  # two judgments can land in one new chunk: a 'yes' wins
                if not judged[j["query_id"]].get(c, (False, None))[0]:
                    judged[j["query_id"]][c] = new
    ids = [c for js in judged.values() for c in js]
    ticker_of = dict(store.conn.execute(
        f"SELECT c.chunk_id, d.ticker FROM chunks c JOIN documents d USING (doc_id) "
        f"WHERE c.chunk_id IN ({','.join('?' * len(ids))})", ids)) if ids else {}
    for row in rows:
        js = judged.get(row["id"], {})
        if not js:
            continue
        tickers = [store.conn.execute("SELECT ticker FROM documents WHERE accession = ?", (acc,)).fetchone()
                   for acc, _ in evidence_pieces(row["gold_evidence"])]
        tickers = [t[0] if t else None for t in tickers]
        target: dict[int, int] = {}  # 'yes' chunk -> index of the one piece it counts for
        for c, (relevant, piece_no) in js.items():
            if not relevant:
                continue
            if piece_no is not None:
                if not 1 <= piece_no <= len(tickers):
                    raise ValueError(f"{row['id']}: chunk {c} has piece {piece_no}, but there are {len(tickers)} pieces")
                target[c] = piece_no - 1
                continue
            same = [i for i, t in enumerate(tickers) if t == ticker_of[c]]
            if len(same) > 1:
                raise ValueError(f"{row['id']}: chunk {c} ({ticker_of[c]}) could count for pieces "
                                 f"{[i + 1 for i in same]}; say which in the 'piece' column of {path.name}")
            if same:
                target[c] = same[0]
            else:
                print(f"WARNING {row['id']}: chunk {c} judged yes, but no evidence piece is from {ticker_of[c]}; ignored")
        for scoring in GOLD_SQL:
            for i, piece in enumerate(row[scoring]):
                piece -= {c for c, (rel, _) in js.items() if not rel}
                piece |= {c for c, t in target.items() if t == i}
    return used


def load_questions(store: MetadataStore, verified_only: bool = False) -> list[dict]:
    """The eval questions with their gold chunks under both scorings (computed once, used by every method)."""
    with open(ROOT / "eval" / "queries.csv", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    for row in rows:
        for scoring in GOLD_SQL:
            row[scoring] = gold_chunks(store, row["gold_evidence"], scoring)
    used = apply_judgments(store, rows, ROOT / "eval" / "pooled_judgments.csv", verified_only)
    if used:
        print(f"Hand judgments used: {used} (eval/pooled_judgments.csv{', verified = yes only' if verified_only else ''})")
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


def report(index, questions: list[dict], k: int) -> dict:
    """Per-question ranks (strict and lenient), then per-type tables for set 1, set 2 and all, for each scoring.
    Returns {scoring: [(question_set, query_type, (hit, reciprocal rank, evidence recall, complete))]}."""
    results = {scoring: [] for scoring in GOLD_SQL}  # (question_set, query_type, result) per question with gold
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
                results[scoring].append((row["question_set"], row["query_type"], result))
        print(f"{row['id']:6} {row['query_type']:14} {cells[0]:>21} {cells[1]:>22}")
    print("(* = some evidence piece is in no stored chunk and is not counted; 'no gold' = question left out)")

    subsets = [(f"set {s}", {s}) for s in sorted({row["question_set"] for row in questions})]
    subsets.append((f"all {len(questions)}", {row["question_set"] for row in questions}))
    for scoring, rows_of in results.items():
        for subset, sets in subsets:
            groups = defaultdict(list)
            for qset, qtype, result in rows_of:
                if qset in sets:
                    groups[qtype].append(result)
            label = f"[{scoring}, {subset}]"
            print(f"\n{label} {'type':14} {'n':>3} {f'Recall@{k}':>10} {'MRR':>6} {f'EvRecall@{k}':>12} "
                  f"{f'Complete@{k}':>12}")
            everything = [r for rows in groups.values() for r in rows]
            for name, rows in sorted(groups.items()) + [("ALL", everything)]:
                if rows:
                    means = [sum(col) / len(rows) for col in zip(*rows)]
                    print(f"{'':{len(label) + 1}}{name:14} {len(rows):3} {means[0]:10.3f} {means[1]:6.3f} "
                          f"{means[2]:12.3f} {means[3]:12.3f}")
    n = len(questions)
    print(f"\nAnswering {n} questions: {search_time:.2f}s ({1000 * search_time / n:.1f} ms per question)")
    return results


def main() -> None:
    args = sys.argv[1:]
    rebuild = "--rebuild" in args  # time a build from scratch instead of loading the saved indexes
    device = "cpu" if "--cpu" in args else None  # None = GPU if available
    verified_only = "--verified-only" in args  # sensitivity check; the official numbers use every judgment row
    k = int(next((a for a in args if a.isdigit()), 10))
    sys.stdout.reconfigure(encoding="utf-8")
    cfg = load_config()
    store = MetadataStore(cfg["paths"]["database"])
    bm, dn = cfg["retrieval"]["bm25"], cfg["retrieval"]["dense"]
    if rebuild:
        cfg["paths"]["bm25_index"].unlink(missing_ok=True)
        cfg["paths"]["dense_index"].unlink(missing_ok=True)
    questions = load_questions(store, verified_only)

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

    print(f"\n=== RRF (BM25 + dense), k={rrf_k}, top {n_cand} from each ===\n")
    indexes = {"bm25": index, "dense": dindex}
    report(SimpleNamespace(search=lambda q, k: fused_search(indexes, q, k, n_cand, rrf_k)), questions, k)

    # Four router versions, set here whatever config.yaml's router_version / classifier say (build_router's defaults).
    for version, clf_name, label in [
            ("frozen", "rules", "OFFICIAL RESULT. Set 1 is in-sample: the rules were designed with those questions "
                                "in view; set 2 was written after the rules were frozen (docs/adr/ADR-009)."),
            ("fixed", "rules", "POST-HOC: 3 rule bugs found on set 2 fixed after seeing set 2; its set 2 scores "
                               "are not held-out."),
            ("fixed", "tfidf", "POST-HOC fixes + question-type classifier (TF-IDF, trained on train/query_types.csv) "
                               "sets the weights."),
            ("fixed", "tfidf+facts", "ROUTER + FACTS: fixed + tfidf, plus the XBRL number lookup (weight "
                                     f"{rc['facts_weight']:g}) when a question names company + metric + period.")]:
        use_facts = clf_name.endswith("+facts")
        clf_name = clf_name.removesuffix("+facts")
        router = build_router(store, cfg, version, clf_name, facts=use_facts)
        if use_facts:
            indexes["facts"] = router.facts
        print(f"\n=== Router {version} + {clf_name}{' + facts' if use_facts else ''} "
              f"(weighted RRF + company/date filters) ===")
        print(label + "\n")
        for row in questions:
            print(f"{row['id']:6} {router.route(row['query']).describe()}")
            if use_facts:
                for hit in router.facts.lookup(row["query"]):
                    print(f"{'':6}   facts: {hit.describe()}")
        print()
        router_results = report(SimpleNamespace(
            search=lambda q, k, r=router: routed_search(r, indexes, q, k, n_cand, rrf_k)[0]), questions, k)

    # Multi-step on top of the last router (fixed + tfidf + facts).
    print("\n=== Router + multi-step (decompose by companies / periods / comparison words; each sub-question "
          "searched with router fixed + tfidf + facts; results interleaved) ===\n")
    for row in questions:
        subs = decompose(row["query"], router.company_terms)
        print(f"{row['id']:6} {len(subs)} sub-question{'s' if len(subs) > 1 else ''}"
              + "".join(f"\n{'':9}{i + 1}. {s}" for i, s in enumerate(subs) if len(subs) > 1))
    print()
    multi_results = report(SimpleNamespace(
        search=lambda q, k: multistep_search(router, indexes, q, k, n_cand, rrf_k).results), questions, k)

    print(f"\n=== Ablation: Complete@{k}, router (fixed + tfidf + facts) vs router + multi-step, all questions ===")
    print(f"{'type':14} {'n':>3} " + " ".join(f"{f'{s} router':>15} {f'{s} multi':>14}" for s in GOLD_SQL))
    for qtype in ("multi_hop", "relational", "contradiction"):
        cells, n = [], 0
        for scoring in GOLD_SQL:
            for results in (router_results, multi_results):
                vals = [r[3] for _, t, r in results[scoring] if t == qtype]
                n = len(vals)
                cells.append(f"{sum(vals) / n:.3f}" if n else "-")
        print(f"{qtype:14} {n:>3} {cells[0]:>15} {cells[1]:>14} {cells[2]:>15} {cells[3]:>14}")
    store.close()


if __name__ == "__main__":
    main()
