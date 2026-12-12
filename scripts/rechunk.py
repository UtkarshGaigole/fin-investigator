"""Re-chunk every stored document with the current `chunking` settings, from the stored text.

No file is parsed again, so a new chunk size takes seconds (chunk-size experiment, requirement G).
Documents ingested before the text was stored must be re-ingested once (scripts/reingest_pdfs.py html pdf).

Usage:  python scripts/rechunk.py
"""
from __future__ import annotations

import logging
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from investigator.config import load_config  # noqa: E402
from investigator.dedup.minhash import detect_with_config  # noqa: E402
from investigator.extraction.relations import build_extractor  # noqa: E402
from investigator.ingestion.pipeline import rechunk_document  # noqa: E402
from investigator.logging_setup import setup_logging  # noqa: E402
from investigator.store.metadata_store import MetadataStore  # noqa: E402

log = logging.getLogger("rechunk")


def main() -> None:
    cfg = load_config()
    setup_logging(cfg["logging"]["level"], cfg["logging"]["file"])
    store = MetadataStore(cfg["paths"]["database"])
    ch = cfg["chunking"]
    extractor = build_extractor(cfg)
    t0 = time.perf_counter()
    rows = store.conn.execute("SELECT doc_id, source_path FROM documents WHERE file_format != 'xbrl_json'").fetchall()
    failed = 0
    for row in rows:
        try:
            rechunk_document(store, row["doc_id"], ch["chunk_words"], ch["overlap_words"], extractor)
        except ValueError as exc:  # no stored text: leave this document's chunks as they are
            failed += 1
            log.error("%s: %s", Path(row["source_path"]).name, exc)
    # New chunks have no signatures yet (re-chunking removed the old ones with their pairs): sign them once.
    log.info("Chunk near-duplicates added: %s", detect_with_config(store, cfg["dedup"]))
    log.info("Re-chunked %d documents (%d words, %d overlap) in %.1fs, %d skipped. Store stats: %s",
             len(rows) - failed, ch["chunk_words"], ch["overlap_words"], time.perf_counter() - t0, failed,
             store.stats())
    store.close()
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
