"""Fill the entities and relations tables for the documents already in the store (A4, A5), then report.

New documents get them at ingestion (ingest_file with an extractor); this script covers the existing corpus.
Incremental: a document is skipped if it already has entities (--all re-does every document).
Prints counts per entity type and per relation type, 5 example relations per type, and writes
eval/relations_sample.csv: 40 random relations (seed 42) with an empty `correct` column for labelling by hand.
The sample is not overwritten once a `correct` value is filled in.

Usage:  python scripts/extract_entities.py [--all]
"""
from __future__ import annotations

import csv
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from investigator.config import load_config  # noqa: E402
from investigator.extraction.relations import Extractor  # noqa: E402
from investigator.store.metadata_store import MetadataStore  # noqa: E402

SAMPLE = ROOT / "eval" / "relations_sample.csv"
SAMPLE_SIZE, SEED = 40, 42


def write_sample(conn) -> None:
    if SAMPLE.exists():
        with open(SAMPLE, newline="", encoding="utf-8") as f:
            if any(r.get("correct", "").strip() for r in csv.DictReader(f)):
                print(f"{SAMPLE.name} has hand labels; not overwritten")
                return
    rows = conn.execute("SELECT r.relation_id, r.chunk_id, d.ticker, r.subject, r.relation, r.object, "
                        "r.subject_from_metadata, r.sentence FROM relations r JOIN documents d USING (doc_id) "
                        "ORDER BY r.relation_id").fetchall()
    sample = sorted(random.Random(SEED).sample(rows, min(SAMPLE_SIZE, len(rows))), key=lambda r: r[0])
    with open(SAMPLE, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["relation_id", "chunk_id", "ticker", "subject", "relation", "object", "subject_from_metadata",
                    "sentence", "correct"])
        w.writerows([*r, ""] for r in sample)
    print(f"{SAMPLE.relative_to(ROOT)}: {len(sample)} relations (seed {SEED}), `correct` to fill in (yes/no)")


def main() -> None:
    cfg = load_config()
    store = MetadataStore(ROOT / cfg["paths"]["database"])
    ex = Extractor(cfg["retrieval"]["facts"]["metrics"], cfg.get("extraction", {}).get("model"))
    done = "" if "--all" in sys.argv else " AND doc_id NOT IN (SELECT DISTINCT doc_id FROM entities)"
    docs = store.conn.execute(f"SELECT doc_id, source_path FROM documents WHERE file_format != 'xbrl_json'{done} "
                              "ORDER BY doc_id").fetchall()
    t0 = time.perf_counter()
    for i, row in enumerate(docs, 1):
        with store.conn:  # one document at a time: an interrupted run keeps what is done
            n_ent, n_rel = ex.run_document(store, row["doc_id"])
        print(f"[{i}/{len(docs)}] doc {row['doc_id']} {Path(row['source_path']).name}: {n_ent} entities, "
              f"{n_rel} relations ({time.perf_counter() - t0:.0f}s)", flush=True)

    conn = store.conn
    print("\nEntities per type:")
    for label, n in conn.execute("SELECT label, COUNT(*) FROM entities GROUP BY label ORDER BY COUNT(*) DESC"):
        print(f"  {label:<8} {n:>8,}")
    print("\nRelations per type (subject from metadata):")
    for rel, n, meta in conn.execute("SELECT relation, COUNT(*), SUM(subject_from_metadata) FROM relations "
                                     "GROUP BY relation ORDER BY COUNT(*) DESC"):
        print(f"  {rel:<14} {n:>6,}  ({meta:,} from metadata)")
    for (rel,) in conn.execute("SELECT DISTINCT relation FROM relations ORDER BY relation").fetchall():
        rows = conn.execute("SELECT relation_id FROM relations WHERE relation = ? ORDER BY relation_id", (rel,)).fetchall()
        ids = sorted(random.Random(SEED).sample([r[0] for r in rows], min(5, len(rows))))
        print(f"\nExamples: {rel}")
        for rid in ids:
            s, o, m, sent, cid = conn.execute("SELECT subject, object, subject_from_metadata, sentence, chunk_id "
                                              "FROM relations WHERE relation_id = ?", (rid,)).fetchone()
            print(f"  ({s}{' [metadata]' if m else ''}) -{rel}-> ({o})   chunk {cid}\n      {sent[:200]}")
    print()
    write_sample(conn)
    store.close()


if __name__ == "__main__":
    main()
