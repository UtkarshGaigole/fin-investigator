"""Ingest every file listed in the download manifest, plus any extra files you pass.

Usage (from the project root):
    python scripts/ingest_corpus.py
    python scripts/ingest_corpus.py data/raw/pdf/AMD_2022_10K.pdf --ticker AMD --form-type 10-K \
        --source-url <where you got it> --license "CC-BY-NC-4.0 (FinanceBench)"

Re-running is safe: documents already in the database are detected as exact duplicates.
Adding a file later only processes that file (incremental ingestion, requirement A7).
"""
from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from investigator.acquisition.edgar_client import read_manifest  # noqa: E402
from investigator.classify.doc_type import DocTypeClassifier  # noqa: E402
from investigator.config import load_config  # noqa: E402
from investigator.extraction.relations import build_extractor  # noqa: E402
from investigator.ingestion.pipeline import ingest_file  # noqa: E402
from investigator.logging_setup import setup_logging  # noqa: E402
from investigator.store.metadata_store import MetadataStore  # noqa: E402

log = logging.getLogger("ingest")


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="*", help="extra files to ingest (not in the manifest)")
    ap.add_argument("--ticker"); ap.add_argument("--company"); ap.add_argument("--form-type")
    ap.add_argument("--period-of-report", help="YYYY-MM-DD"); ap.add_argument("--source-url")
    ap.add_argument("--license")
    ap.add_argument("--skip-manifest", action="store_true", help="only ingest the extra files")
    return ap.parse_args()


def main() -> None:
    args = parse_args()
    cfg = load_config()
    setup_logging(cfg["logging"]["level"], cfg["logging"]["file"])
    store = MetadataStore(cfg["paths"]["database"])
    ch = cfg["chunking"]
    doc_classifier = DocTypeClassifier.load(cfg["paths"]["doc_type_model"])  # None until trained
    extractor = build_extractor(cfg)

    jobs = [] if args.skip_manifest else \
        [(ROOT / rec["local_path"], rec) for rec in read_manifest(cfg["paths"]["manifest"])]
    extra_meta = {k: v for k, v in {
        "ticker": args.ticker, "company": args.company, "form_type": args.form_type,
        "period_of_report": args.period_of_report, "source_url": args.source_url,
        "license": args.license}.items() if v}
    jobs += [(Path(p).resolve(), dict(extra_meta)) for p in args.files]

    t0 = time.perf_counter()
    stored = {r[0] for r in store.conn.execute("SELECT source_path FROM documents")}
    added = dupes = failed = skipped = 0
    for path, meta in jobs:
        if str(path) in stored:  # already ingested: skip the slow parse (scripts/reingest_pdfs.py re-processes)
            skipped += 1
            continue
        try:
            res = ingest_file(store, path, meta, ch["chunk_words"], ch["overlap_words"], cfg["dedup"], doc_classifier,
                              extractor)
            added += res.status == "added"
            dupes += res.status == "exact_duplicate"
        except Exception:  # keep going; one bad file must not stop the corpus build
            failed += 1
            log.exception("Failed to ingest %s", path)
    log.info("Ingested in %.1fs: %d added, %d duplicates, %d failed, %d already stored",
             time.perf_counter() - t0, added, dupes, failed, skipped)
    log.info("Store stats: %s", store.stats())
    store.close()


if __name__ == "__main__":
    main()
