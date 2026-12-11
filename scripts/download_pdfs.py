"""Download the annual-report PDFs listed under `pdf_sources` in config/config.yaml.

Usage (from the project root):
    python scripts/download_pdfs.py

Files go to data/raw/pdf/. Each new file gets one line in data/raw/manifest.jsonl
(source URL, SHA-256, size, download time), so `scripts/ingest_corpus.py` ingests it
like every other file. Safe to re-run: files already on disk are skipped.

Most PDFs come from company investor-relations websites; the Microsoft annual report comes
from SEC EDGAR (sent with the SEC-style User-Agent from config). Entries marked `manual: true`
block scripts, so the script only tells you which link to open in a browser.
"""
from __future__ import annotations

import logging
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from investigator.acquisition.edgar_client import (  # noqa: E402
    LICENSE_NOTE as EDGAR_LICENSE_NOTE, append_manifest, manifest_record, read_manifest, sha256,
)
from investigator.config import PROJECT_ROOT, load_config  # noqa: E402
from investigator.logging_setup import setup_logging  # noqa: E402

log = logging.getLogger("download_pdfs")

LICENSE_NOTE = ("Company-published annual report from its investor-relations website; "
                "used locally for academic research, not redistributed")


def fetch_pdf(session: requests.Session, url: str, sec_user_agent: str) -> bytes:
    # SEC asks for a plain "Name e-mail" User-Agent; other sites get a browser-style one.
    headers = {"User-Agent": sec_user_agent} if "sec.gov" in url else None
    resp = session.get(url, timeout=180, allow_redirects=True, headers=headers)
    resp.raise_for_status()
    content = resp.content
    # Some sites answer a blocked request with an HTML page and status 200:
    # check the file really is a PDF before saving it.
    if not content.startswith(b"%PDF"):
        raise ValueError(f"Not a PDF (got {resp.headers.get('content-type')}): {url}")
    return content


def main() -> None:
    cfg = load_config()
    setup_logging(cfg["logging"]["level"], cfg["logging"]["file"])
    raw_dir: Path = cfg["paths"]["raw_dir"]
    manifest: Path = cfg["paths"]["manifest"]
    names = {c["ticker"]: c["name"] for c in cfg["corpus"]["companies"]}
    known = {r["local_path"] for r in read_manifest(manifest)}

    session = requests.Session()
    contact = cfg["sec"]["user_agent"]
    session.headers.update({
        "User-Agent": f"Mozilla/5.0 (academic research; {contact})",
        "Accept": "application/pdf,*/*",
    })

    failed = 0
    manual_missing = []
    for src in cfg.get("pdf_sources", []):
        dest = raw_dir / "pdf" / src["file"]
        rel = (dest.relative_to(PROJECT_ROOT) if dest.is_relative_to(PROJECT_ROOT) else dest).as_posix()
        try:
            if dest.exists():
                content, fresh = dest.read_bytes(), False
                if not content.startswith(b"%PDF"):
                    raise ValueError(f"{rel} exists but is not a PDF; delete it and download again")
            elif src.get("manual"):
                manual_missing.append(src)
                continue
            else:
                content = fetch_pdf(session, src["url"], contact)
                dest.parent.mkdir(parents=True, exist_ok=True)
                part = dest.with_name(dest.name + ".part")  # an interrupted write never leaves a file at dest
                part.write_bytes(content)
                part.replace(dest)
                fresh = True
                time.sleep(1)  # be polite to the company websites
        except Exception as exc:  # keep going: one broken link should not stop the rest
            failed += 1
            log.error("FAILED %s: %s", src["file"], exc)
            continue

        if rel not in known:
            append_manifest(manifest, manifest_record(
                local_path=rel, source_url=src["url"], landing_page=src.get("landing_page"),
                sha256=sha256(content), size_bytes=len(content), file_format="pdf",
                ticker=src["ticker"], company=names.get(src["ticker"]), cik=src["cik"],
                form_type="annual report PDF", doc_type=src["doc_type"],
                accession=src.get("accession"), filing_date=src.get("filing_date"),
                period_of_report=src["period_of_report"], license=EDGAR_LICENSE_NOTE if "sec.gov" in src["url"] else LICENSE_NOTE))
            known.add(rel)
        log.info("%s %s (%.1f MB)", "downloaded" if fresh else "exists    ", rel, len(content) / 1e6)

    for src in manual_missing:
        log.warning("MANUAL STEP: open %s in a web browser, save the file as data/raw/pdf/%s, "
                    "then re-run this script.", src["url"], src["file"])
    if failed:
        log.error("%d file(s) failed. Download them by hand from the landing_page in "
                  "config/config.yaml, save them under data/raw/pdf/ with the listed file name, "
                  "then re-run this script to record them in the manifest.", failed)
        sys.exit(1)
    log.info("Done. Manifest: %s", manifest)


if __name__ == "__main__":
    main()
