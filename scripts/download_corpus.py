"""Download the frozen corpus from SEC EDGAR.

Usage (from the project root):
    python scripts/download_corpus.py

Safe to re-run: files already on disk are skipped and not added to the manifest twice.
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from investigator.acquisition.edgar_client import (  # noqa: E402
    ARCHIVE_URL, COMPANYFACTS_URL, EdgarClient, append_manifest, manifest_record,
    read_manifest, select_filings, sha256,
)
from investigator.config import PROJECT_ROOT, load_config  # noqa: E402
from investigator.logging_setup import setup_logging  # noqa: E402

log = logging.getLogger("download")


def main() -> None:
    cfg = load_config()
    setup_logging(cfg["logging"]["level"], cfg["logging"]["file"])
    raw_dir: Path = cfg["paths"]["raw_dir"]
    manifest: Path = cfg["paths"]["manifest"]
    known = {r["local_path"] for r in read_manifest(manifest)}

    client = EdgarClient(**cfg["sec"])

    def save(url: str, dest: Path, **meta) -> None:
        rel = (dest.relative_to(PROJECT_ROOT) if dest.is_relative_to(PROJECT_ROOT) else dest).as_posix()
        content, fresh = client.download_to(url, dest)
        if rel not in known:
            append_manifest(manifest, manifest_record(
                local_path=rel, source_url=url, sha256=sha256(content),
                size_bytes=len(content), **meta))
            known.add(rel)
        log.info("%s %s", "downloaded" if fresh else "exists   ", rel)

    for co in cfg["corpus"]["companies"]:
        cik, ticker = co["cik"], co["ticker"]
        rows = client.recent_filings(cik)
        picks = [(form, f) for form, limit in cfg["corpus"]["filings_per_form"].items()
                 for f in select_filings(rows, form, limit)]
        for extra in cfg["corpus"].get("extra_filings", []):
            if extra["ticker"] != ticker:
                continue
            found = [r for r in rows if r["accessionNumber"] == extra["accession"]]
            if not found:
                log.warning("Extra filing %s %s not in SEC's recent filings list", ticker, extra["accession"])
                continue
            picks.append((found[0]["form"], found[0]))
        for form, f in picks:
            acc = f["accessionNumber"]
            acc_nodash = acc.replace("-", "")
            if form == "8-K":
                name = client.exhibit_99_name(cik, acc)
                if not name:
                    log.warning("No EX-99 found in %s %s", ticker, acc)
                    continue
                doc_type = "8-K EX-99.1 press release"
            else:
                name = f["primaryDocument"]
                doc_type = form
            url = ARCHIVE_URL.format(cik=cik, acc_nodash=acc_nodash, name=name)
            dest = raw_dir / ticker / form.replace("-", "").replace("/", "_") / f"{acc}_{name}"
            save(url, dest, file_format="html", ticker=ticker, company=co["name"], cik=cik,
                 form_type=form, doc_type=doc_type, accession=acc,
                 filing_date=f.get("filingDate"), period_of_report=f.get("reportDate"))

        if cfg["corpus"].get("download_companyfacts"):
            url = COMPANYFACTS_URL.format(cik=cik)
            dest = raw_dir / ticker / "xbrl" / f"companyfacts_{ticker}.json"
            save(url, dest, file_format="xbrl_json", ticker=ticker, company=co["name"], cik=cik,
                 form_type="XBRL companyfacts", doc_type="XBRL companyfacts")

    log.info("Done. Manifest: %s", manifest)


if __name__ == "__main__":
    main()
