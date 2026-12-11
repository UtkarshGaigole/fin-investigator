"""Pool the top chunks of every retrieval method per question, for judging relevance by hand.

For each question: run BM25, dense, RRF and the router; take each method's top 5; drop duplicates;
print company, document type, accession, section and text of every pooled chunk, which methods found
it at which rank, and whether it already counts as correct (strict: gold filing; lenient: same company).

Usage:  python scripts/pool_judgments.py [question ids...] [--blind]     (no ids: all questions)
        python scripts/pool_judgments.py q05 q06 --blind > pool.txt

--blind: for judging without bias. Hides which methods found a chunk and whether it already counts as
correct, and shows the chunks in a random but repeatable order (fixed seed). Chunk ids stay visible.
"""
from __future__ import annotations

import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from eval_retrieval import load_questions  # noqa: E402  (same folder: same gold rules as the evaluation)
from investigator.config import load_config  # noqa: E402
from investigator.retrieval import bm25, dense  # noqa: E402
from investigator.retrieval.fusion import fused_search  # noqa: E402
from investigator.retrieval.router import Router, routed_search  # noqa: E402
from investigator.store.metadata_store import MetadataStore  # noqa: E402

TOP = 5
SEED = 2026  # fixed: --blind shows the same random order on every run


def main() -> None:
    blind = "--blind" in sys.argv
    wanted = {a for a in sys.argv[1:] if not a.startswith("--")}
    sys.stdout.reconfigure(encoding="utf-8")
    cfg = load_config()
    store = MetadataStore(cfg["paths"]["database"])
    bm, dn, fu, rc = (cfg["retrieval"][key] for key in ("bm25", "dense", "fusion", "router"))
    questions = [q for q in load_questions(store) if not wanted or q["id"] in wanted]
    if wanted - {q["id"] for q in questions}:
        sys.exit(f"Unknown question ids: {', '.join(sorted(wanted - {q['id'] for q in questions}))}")

    indexes = {
        "bm25": bm25.load_or_build(store, cfg["paths"]["bm25_index"], bm["k1"], bm["b"], bm["remove_query_stopwords"]),
        "dense": dense.load_or_build(store, cfg["paths"]["dense_index"], dn["model"], dn["query_prefix"],
                                     dn["batch_size"])[0],
    }
    router = Router(store, cfg["corpus"]["companies"], rc["exact_weights"], rc["default_weights"])
    methods = {
        "BM25": lambda q: indexes["bm25"].search(q, TOP),
        "dense": lambda q: indexes["dense"].search(q, TOP),
        "RRF": lambda q: fused_search(indexes, q, TOP, fu["candidates"], fu["rrf_k"]),
        "router": lambda q: routed_search(router, indexes, q, TOP, fu["candidates"], fu["rrf_k"])[0],
    }

    for q in questions:
        found: dict[int, list[tuple[str, int]]] = {}  # chunk_id -> [(method, rank)], first-seen order
        for name, search in methods.items():
            for rank, (cid, _) in enumerate(search(q["query"]), start=1):
                found.setdefault(cid, []).append((name, rank))
        strict, lenient = set().union(*q["strict"]), set().union(*q["lenient"])
        pool = sorted(found, key=lambda c: (min(r for _, r in found[c]), -len(found[c])))  # best rank, then agreement
        if blind:  # random order, the same on every run: seeded per question, independent of method ranks
            pool = sorted(pool)
            random.Random(f"{SEED}-{q['id']}").shuffle(pool)

        print(f"\n{'=' * 100}\n{q['id']} [{q['query_type']}] {q['query']}")
        print(f"Gold answer: {q['gold_answer']}")
        if blind:
            print(f"Pool: {len(pool)} chunks. Judge each: does this chunk help answer the question? yes / no")
        else:
            print(f"Pool: {len(pool)} chunks from {len(methods)} methods x top {TOP}; "
                  f"{len(set(pool) & strict)} strict-correct, "
                  f"{len(set(pool) & (lenient - strict))} lenient-only")
        for cid in pool:
            row = store.conn.execute(
                "SELECT d.ticker, d.form_type, d.doc_type, d.accession, c.section, c.page, c.text "
                "FROM chunks c JOIN documents d USING (doc_id) WHERE c.chunk_id = ?", (cid,)).fetchone()
            mark = ("CORRECT (strict)" if cid in strict else
                    "CORRECT (lenient: same company)" if cid in lenient else "not judged")
            page = f" | page {row['page']}" if row["page"] else ""
            if blind:
                print(f"\n--- chunk {cid} | judgment: ___")
            else:
                print(f"\n--- chunk {cid} | {mark} | found by {', '.join(f'{m} #{r}' for m, r in found[cid])}")
            print(f"    {row['ticker']} | {row['form_type']} ({row['doc_type']}) | {row['accession'] or 'no accession'}"
                  f" | {row['section'] or 'no section'}{page}")
            print(row["text"])
    store.close()


if __name__ == "__main__":
    main()
