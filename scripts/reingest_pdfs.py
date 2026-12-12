"""Re-process every document of the given formats already in the database, keeping its metadata.

Use this after a loader change (e.g. the fake-bold fix). Default: only PDFs; other formats stay as they are.

Usage:  python scripts/reingest_pdfs.py            (PDFs)
        python scripts/reingest_pdfs.py html pdf   (any of: html pdf txt)
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from investigator.classify.doc_type import DocTypeClassifier  # noqa: E402
from investigator.config import load_config  # noqa: E402
from investigator.extraction.relations import build_extractor  # noqa: E402
from investigator.ingestion.pipeline import ingest_file  # noqa: E402
from investigator.logging_setup import setup_logging  # noqa: E402
from investigator.store.metadata_store import MetadataStore  # noqa: E402

log = logging.getLogger("reingest")


def main() -> None:
    cfg = load_config()
    setup_logging(cfg["logging"]["level"], cfg["logging"]["file"])
    store = MetadataStore(cfg["paths"]["database"])
    ch = cfg["chunking"]
    doc_classifier = DocTypeClassifier.load(cfg["paths"]["doc_type_model"])  # None until trained
    extractor = build_extractor(cfg)
    formats = sys.argv[1:] or ["pdf"]
    pdfs = store.conn.execute(
        f"SELECT doc_id, source_path FROM documents WHERE file_format IN ({', '.join('?' * len(formats))})",
        formats).fetchall()
    log.info("Re-ingesting %d documents (%s)", len(pdfs), ", ".join(formats))
    for row in pdfs:
        meta = store.document_metadata(row["doc_id"])
        try:
            with store.conn:  # delete + re-add succeed together, or the old document stays
                store.delete_document(row["doc_id"])
                res = ingest_file(store, Path(row["source_path"]), meta, ch["chunk_words"], ch["overlap_words"],
                                  cfg["dedup"], doc_classifier, extractor)
        except Exception:  # keep going; the failed document is left unchanged
            log.exception("Failed to re-ingest %s, old version kept", row["source_path"])
            continue
        log.info("%s -> doc %s, %d chunks", Path(row["source_path"]).name, res.doc_id, res.n_chunks)
    log.info("Store stats: %s", store.stats())
    store.close()


if __name__ == "__main__":
    main()
