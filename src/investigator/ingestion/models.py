"""Core data objects that flow through the pipeline.

Document  = one source file after text extraction (with its metadata).
Chunk     = a retrievable passage of a Document, with offsets back into it
            so every answer can cite exactly where its evidence came from.
Fact      = one structured XBRL number (entity, concept, period, value, source).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Document:
    text: str
    source_path: str
    file_format: str                       # html | pdf | xbrl_json | txt
    metadata: dict = field(default_factory=dict)
    # For PDFs: list of (page_number, char_offset_where_page_starts)
    page_offsets: list[tuple[int, int]] = field(default_factory=list)
    # Section headings detected in the text: (char_offset, heading)
    section_offsets: list[tuple[int, str]] = field(default_factory=list)


@dataclass
class Chunk:
    doc_id: int
    chunk_index: int
    text: str
    char_start: int
    char_end: int
    section: Optional[str] = None
    page: Optional[int] = None


@dataclass
class Fact:
    cik: int
    entity_name: str
    taxonomy: str          # us-gaap, dei, ...
    concept: str           # e.g. Revenues
    label: str
    unit: str              # USD, USD/shares, shares
    value: float
    period_start: Optional[str]   # None for point-in-time (balance sheet) facts
    period_end: str
    fiscal_year: Optional[int]
    fiscal_period: Optional[str]  # FY, Q1, Q2, Q3
    form: Optional[str]           # filing that reported it (10-K, 10-Q, ...)
    accession: Optional[str]
    filed: Optional[str]
    frame: Optional[str]          # SEC calendar frame, e.g. CY2024Q3
