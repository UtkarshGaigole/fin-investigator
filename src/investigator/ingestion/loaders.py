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
from collections import Counter
from pathlib import Path
from typing import Iterable

from bs4 import BeautifulSoup, NavigableString

from .models import Document, Fact

BLOCK_TAGS = ["p", "div", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "table", "section"]
SECTION_RE = re.compile(r"^(part\s+[ivx]+|item\s+\d{1,2}[a-c]?)\b[.:]?\s*(.{0,100})$", re.I)
# Leading symbols in SEC tables sit in their own cells: "$" | "1,234" | ")" ...
_PREFIX_CELLS = {"$", "(", "($", "$("}
_SUFFIX_CELLS = {"%", ")", "%)", ")%"}
# SEC HTML puts the bullet in its own <span>; the gap after it is CSS padding, not a space.
_GLUED_BULLET = re.compile(r"([•●▪◦■])(?=[^\W_]|\$)")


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
    """Collapse whitespace inside lines, put a space after a bullet glued to its text, drop empty lines."""
    lines = (_GLUED_BULLET.sub(r"\1 ", re.sub(r"[ \t ​]+", " ", ln)).strip() for ln in text.split("\n"))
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


def remove_page_headers(pages: list[str], edge: int = 3, min_pages: int = 5) -> list[str]:
    """Drop running headers/footers ("Apple Inc. | 2026 Form 10-K | 45", "38 intel Risk Factors").
    A line is a header/footer if it is among the first or last `edge` lines on >= min_pages pages and
    never appears anywhere else on a page. That second condition keeps table headers that also repeat
    mid-page ("(In millions)", "Year Ended ..."). Numbers are masked ("#") so changing page numbers match.
    No share-of-pages threshold: NVIDIA's headers sit on only 14-18% of its 175 pages."""
    def edge_idx(lines: list[str]) -> set[int]:
        return set(range(min(edge, len(lines)))) | set(range(max(len(lines) - edge, 0), len(lines)))

    def key(line: str) -> str:
        return re.sub(r"\d+", "#", line)

    split = [p.split("\n") if p else [] for p in pages]
    at_edge, mid_page = Counter(), set()
    for lines in split:
        idx = edge_idx(lines)
        at_edge.update({key(lines[i]) for i in idx})
        mid_page.update(key(ln) for i, ln in enumerate(lines) if i not in idx)
    repeated = {k for k, n in at_edge.items() if n >= min_pages and k not in mid_page}
    return ["\n".join(ln for i, ln in enumerate(lines) if not (i in edge_idx(lines) and key(ln) in repeated))
            for lines in split]


def load_pdf(path: Path, metadata: dict | None = None) -> Document:
    import pdfplumber  # imported lazily: only needed for PDFs

    parts = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            # Designed PDFs often fake bold text by drawing each letter twice at almost the
            # same position. Without de-duplication we get "rreevveennuuee" instead of "revenue".
            # extra_attrs=(): the two copies can differ in style info. tolerance 1.5 (pt): 2.0 also
            # merges real narrow double letters ("ll" in "collectively"), checked on the Intel report.
            # x_tolerance=2 (default 3): the MSFT annual report has no space characters and word gaps
            # of only 2.2-2.8 pt, so the default glued words together. 1.5 or less splits "Final y"
            # (Intel). Measured on all six PDFs, see docs/adr/ADR-008-pdf-word-spacing.md.
            parts.append(clean_lines(page.dedupe_chars(tolerance=1.5, extra_attrs=())
                                     .extract_text(x_tolerance=2) or ""))
    parts = remove_page_headers(parts)
    page_offsets, offset = [], 0
    for i, page_text in enumerate(parts, start=1):
        page_offsets.append((i, offset))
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
