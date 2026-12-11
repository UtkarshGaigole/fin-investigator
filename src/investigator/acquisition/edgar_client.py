"""Polite downloader for SEC EDGAR.

Responsibilities
- Respect SEC fair access: declared User-Agent, rate limit, retry with back-off.
- Select filings (10-K, 10-Q, results 8-Ks) from a company's submission history.
- Save raw bytes unchanged + one manifest line per file (provenance record).

Raw files are never modified afterwards: every later step can be re-run from them.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Optional

import requests
from bs4 import BeautifulSoup

log = logging.getLogger(__name__)

SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
COMPANYFACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
ARCHIVE_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{acc_nodash}/{name}"
INDEX_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{acc_nodash}/{acc}-index.htm"
LICENSE_NOTE = "SEC EDGAR public filing (U.S. government dissemination; company-authored content)"


class EdgarClient:
    def __init__(self, user_agent: str, requests_per_second: float = 5, max_retries: int = 4):
        if "@" not in user_agent:
            raise ValueError("SEC requires a User-Agent with contact e-mail, e.g. 'Name name@mail.com'")
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": user_agent, "Accept-Encoding": "gzip, deflate"})
        self.min_interval = 1.0 / requests_per_second
        self.max_retries = max_retries
        self._last_request = 0.0

    # ---------- low-level HTTP ----------
    def get(self, url: str) -> requests.Response:
        for attempt in range(self.max_retries + 1):
            wait = self.min_interval - (time.monotonic() - self._last_request)
            if wait > 0:
                time.sleep(wait)
            self._last_request = time.monotonic()
            try:
                resp = self.session.get(url, timeout=60)
            except (requests.ConnectionError, requests.Timeout) as exc:  # network blip: retry like a 503
                if attempt == self.max_retries:
                    raise
                log.warning("%s for %s, retry in %ss", type(exc).__name__, url, 2 ** attempt)
                time.sleep(2 ** attempt)
                continue
            if resp.status_code == 200:
                return resp
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < self.max_retries:
                backoff = 2 ** attempt
                log.warning("HTTP %s for %s, retry in %ss", resp.status_code, url, backoff)
                time.sleep(backoff)
                continue
            resp.raise_for_status()
        raise RuntimeError(f"Failed after retries: {url}")

    # ---------- filing selection ----------
    def recent_filings(self, cik: int) -> list[dict]:
        """Return the company's recent filings as a list of dicts (one per filing)."""
        data = self.get(SUBMISSIONS_URL.format(cik=cik)).json()
        return submissions_to_rows(data)

    def exhibit_99_name(self, cik: int, accession: str) -> Optional[str]:
        """Find the EX-99.1 press-release file inside an 8-K filing."""
        url = INDEX_URL.format(cik=cik, acc_nodash=accession.replace("-", ""), acc=accession)
        return find_exhibit_in_index(self.get(url).text, prefix="EX-99")

    # ---------- saving ----------
    def download_to(self, url: str, dest: Path) -> tuple[bytes, bool]:
        """Download url to dest unless already present. Returns (bytes, was_downloaded)."""
        if dest.exists():
            return dest.read_bytes(), False
        content = self.get(url).content
        dest.parent.mkdir(parents=True, exist_ok=True)
        part = dest.with_name(dest.name + ".part")  # an interrupted write never leaves a file at dest
        part.write_bytes(content)
        part.replace(dest)
        return content, True


def submissions_to_rows(data: dict) -> list[dict]:
    """SEC stores recent filings column-wise (one list per field); turn into rows."""
    recent = data.get("filings", {}).get("recent", {})
    keys = list(recent.keys())
    n = len(recent.get("accessionNumber", []))
    return [{k: recent[k][i] for k in keys} for i in range(n)]


def select_filings(rows: list[dict], form: str, limit: int) -> list[dict]:
    """Most recent `limit` filings of a form. For 8-K keep only Item 2.02 (results of operations)."""
    picked = []
    for row in rows:  # SEC lists newest first
        if row.get("form") != form:
            continue
        if form == "8-K" and "2.02" not in str(row.get("items", "")):
            continue
        picked.append(row)
        if len(picked) >= limit:
            break
    return picked


def find_exhibit_in_index(index_html: str, prefix: str = "EX-99") -> Optional[str]:
    """Parse an EDGAR filing index page and return the file name whose Type starts with prefix."""
    soup = BeautifulSoup(index_html, "lxml")
    for row in soup.select("table.tableFile tr"):
        cells = [c.get_text(strip=True) for c in row.find_all("td")]
        if len(cells) >= 4 and cells[3].upper().startswith(prefix):
            link = row.find("a")
            if link and link.get("href"):
                return link["href"].rsplit("/", 1)[-1]
    # Fallback: a linked .htm whose name looks like an exhibit 99
    for a in soup.find_all("a", href=True):
        name = a["href"].rsplit("/", 1)[-1]
        if re.search(r"ex[-_]?99", name, re.I) and name.lower().endswith((".htm", ".html")):
            return name
    return None


def sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def manifest_record(**fields) -> dict:
    fields.setdefault("downloaded_at", datetime.now(timezone.utc).isoformat(timespec="seconds"))
    fields.setdefault("license", LICENSE_NOTE)
    return fields


def append_manifest(path: Path, record: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record) + "\n")


def read_manifest(path: Path) -> Iterator[dict]:
    if not Path(path).exists():
        return
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                yield json.loads(line)
