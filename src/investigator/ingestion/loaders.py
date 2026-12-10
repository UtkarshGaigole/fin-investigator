"""Format-specific loaders: raw file -> Document (and Facts for XBRL).

Design decisions (see docs/adr/ADR-004-text-extraction.md):
- HTML: keep tables, but flatten each table row to "cell | cell | cell" so numbers stay
  next to their row label. Hidden inline-XBRL headers are removed (they are machine
  metadata, not readable text, and would pollute retrieval).
- PDF: extract text page by page and remember where each page starts, so evidence can
  be cited by page number.
- XBRL JSON: not prose. It becomes structured Facts (for exact numeric lookup and
  verification) plus a short text summary so the file is still a registered Document.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Iterable

from bs4 import BeautifulSoup, NavigableString

from .models import Document, Fact

BLOCK_TAGS = ["p", "div", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "table", "section"]
SECTION_RE = re.compile(r"^(part\s+[ivx]+|item\s+\d{1,2}[a-c]?)\b[.:]?\s*(.{0,100})$", re.I)
# Leading symbols in SEC tables sit in their own cells: "$" | "1,234" | ")" ...
_PREFIX_CELLS = {"$", "(", "($", "$("}
_SUFFIX_CELLS = {"%", ")", "%)", ")%"}


def detect_format(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in (".htm", ".html"):
        return "html"
    if ext == ".pdf":
        return "pdf"
    if ext == ".json":
        return "xbrl_json"
    if ext in (".txt", ".md"):
        return "txt"
    raise ValueError(f"Unsupported file type: {path.name}")


def clean_lines(text: str) -> str:
    """Collapse whitespace inside lines and drop empty lines."""
    lines = (re.sub(r"[ \t ​]+", " ", ln).strip() for ln in text.split("\n"))
    return "\n".join(ln for ln in lines if ln)


def find_sections(text: str) -> list[tuple[int, str]]:
    """Detect 10-K/10-Q style headings ('Item 1A. Risk Factors') with their char offsets.
    Lines containing '|' are table rows (e.g. the table of contents) and are skipped."""
    sections, offset = [], 0
    for line in text.split("\n"):
        if "|" not in line and len(line) <= 120:
            m = SECTION_RE.match(line)
            if m:
                sections.append((offset, line.strip()))
        offset += len(line) + 1
    return sections


def _merge_cells(cells: list[str]) -> list[str]:
    merged: list[str] = []
    carry = ""
    for c in cells:
        if c in _PREFIX_CELLS:
            carry += c
            continue
        if c in _SUFFIX_CELLS and merged:
            merged[-1] += c
            continue
        merged.append(carry + c)
        carry = ""
    return merged


def html_to_text(html: str) -> str:
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "head"]):
        tag.decompose()
    # Inline XBRL header block (ix:header) and anything explicitly hidden
    for tag in soup.find_all(lambda t: t.name and (t.name.endswith(":header")
                                                   or "display:none" in t.get("style", "").replace(" ", "").lower())):
        tag.decompose()
    for table in soup.find_all("table"):
        rows = []
        for tr in table.find_all("tr"):
            cells = [re.sub(r"\s+", " ", td.get_text(" ")).strip() for td in tr.find_all(["td", "th"])]
            cells = _merge_cells([c for c in cells if c])
            if cells:
                rows.append(" | ".join(cells))
        table.replace_with(NavigableString("\n" + "\n".join(rows) + "\n"))
    for br in soup.find_all("br"):
        br.replace_with("\n")
    for tag in soup.find_all(BLOCK_TAGS):
        tag.append("\n")
    return clean_lines(soup.get_text())


def load_html(path: Path, metadata: dict | None = None) -> Document:
    raw = Path(path).read_bytes().decode("utf-8", errors="replace")
    text = html_to_text(raw)
    return Document(text=text, source_path=str(path), file_format="html",
                    metadata=dict(metadata or {}), section_offsets=find_sections(text))


def load_pdf(path: Path, metadata: dict | None = None) -> Document:
    import pdfplumber  # imported lazily: only needed for PDFs

    parts, page_offsets, offset = [], [], 0
    with pdfplumber.open(path) as pdf:
        for i, page in enumerate(pdf.pages, start=1):
            # Designed PDFs often fake bold text by drawing each letter twice at almost the
            # same position. Without de-duplication we get "rreevveennuuee" instead of "revenue".
            # extra_attrs=(): the two copies can differ in style info. tolerance 1.5 (pt): 2.0 also
            # merges real narrow double letters ("ll" in "collectively"), checked on the Intel report.
            page_text = clean_lines(page.dedupe_chars(tolerance=1.5, extra_attrs=()).extract_text() or "")
            page_offsets.append((i, offset))
            parts.append(page_text)
            offset += len(page_text) + 1
    text = "\n".join(parts)
    return Document(text=text, source_path=str(path), file_format="pdf",
                    metadata=dict(metadata or {}), page_offsets=page_offsets,
                    section_offsets=find_sections(text))


def load_txt(path: Path, metadata: dict | None = None) -> Document:
    text = clean_lines(Path(path).read_text(encoding="utf-8", errors="replace"))
    return Document(text=text, source_path=str(path), file_format="txt",
                    metadata=dict(metadata or {}), section_offsets=find_sections(text))


def iter_companyfacts(data: dict, taxonomies: Iterable[str] = ("us-gaap", "dei")) -> Iterable[Fact]:
    cik, name = int(data.get("cik", 0)), data.get("entityName", "")
    for tax in taxonomies:
        for concept, body in data.get("facts", {}).get(tax, {}).items():
            label = body.get("label") or concept
            for unit, points in body.get("units", {}).items():
                for p in points:
                    yield Fact(cik=cik, entity_name=name, taxonomy=tax, concept=concept, label=label,
                               unit=unit, value=float(p["val"]), period_start=p.get("start"),
                               period_end=p["end"], fiscal_year=p.get("fy"), fiscal_period=p.get("fp"),
                               form=p.get("form"), accession=p.get("accn"), filed=p.get("filed"),
                               frame=p.get("frame"))


def load_xbrl_json(path: Path, metadata: dict | None = None) -> tuple[Document, list[Fact]]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    facts = list(iter_companyfacts(data))
    concepts = sorted({f.concept for f in facts})
    summary = (f"XBRL company facts for {data.get('entityName', '')} (CIK {data.get('cik', '')}): "
               f"{len(facts)} reported values across {len(concepts)} concepts.")
    doc = Document(text=summary, source_path=str(path), file_format="xbrl_json",
                   metadata=dict(metadata or {}))
    return doc, facts
