"""SQLite store for documents, chunks and XBRL facts (requirement A6).

Why SQLite: one file, no server, part of Python's standard library, supports SQL filters
on metadata (company, form, period) that the temporal and exact-term retrieval will need.

Exact-duplicate detection (requirement A3, first half): every document gets a hash of its
*normalised* text. A second file with the same content (even with a different name or
format wrapper) is rejected. Near-duplicates: investigator/dedup/minhash.py (tables below).
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from pathlib import Path
from typing import Iterable, Optional

from ..ingestion.models import Chunk, Document, Fact

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    doc_id           INTEGER PRIMARY KEY AUTOINCREMENT,
    content_hash     TEXT NOT NULL UNIQUE,
    source_path      TEXT NOT NULL,
    file_format      TEXT NOT NULL,
    ticker           TEXT,
    company          TEXT,
    cik              INTEGER,
    form_type        TEXT,
    doc_type         TEXT,
    doc_class        TEXT,            -- filled later by the automatic classifier (A2)
    accession        TEXT,
    filing_date      TEXT,
    period_of_report TEXT,
    source_url       TEXT,
    license          TEXT,
    n_chars          INTEGER,
    ingested_at      TEXT DEFAULT (datetime('now')),
    extra_json       TEXT,
    text             TEXT,            -- extracted text: re-chunking needs no re-parse
    page_offsets_json TEXT            -- PDF: [[page_no, char_offset], ...]
);
CREATE TABLE IF NOT EXISTS chunks (
    chunk_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_id      INTEGER NOT NULL REFERENCES documents(doc_id),
    chunk_index INTEGER NOT NULL,
    text        TEXT NOT NULL,
    char_start  INTEGER NOT NULL,
    char_end    INTEGER NOT NULL,
    section     TEXT,
    page        INTEGER,
    UNIQUE (doc_id, chunk_index)
);
CREATE TABLE IF NOT EXISTS facts (
    fact_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_id        INTEGER NOT NULL REFERENCES documents(doc_id),
    cik           INTEGER, entity_name TEXT, taxonomy TEXT, concept TEXT, label TEXT,
    unit          TEXT, value REAL, period_start TEXT, period_end TEXT,
    fiscal_year   INTEGER, fiscal_period TEXT, form TEXT, accession TEXT, filed TEXT, frame TEXT
);
-- Near-duplicates (requirement A3, second half; investigator/dedup/minhash.py). item_id / id_a / id_b are
-- doc_ids at level 'document' and chunk_ids at level 'chunk'.
CREATE TABLE IF NOT EXISTS minhash_signatures (
    level TEXT NOT NULL, item_id INTEGER NOT NULL, signature BLOB, n_shingles INTEGER NOT NULL,
    PRIMARY KEY (level, item_id));
CREATE TABLE IF NOT EXISTS near_duplicates (
    id_a INTEGER NOT NULL, id_b INTEGER NOT NULL, level TEXT NOT NULL, jaccard_estimate REAL NOT NULL,
    containment_estimate REAL NOT NULL, PRIMARY KEY (level, id_a, id_b));
-- Named entities and pattern relations per chunk (requirements A4, A5; investigator/extraction/).
-- Offsets are characters within the chunk text.
CREATE TABLE IF NOT EXISTS entities (
    entity_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    chunk_id    INTEGER NOT NULL REFERENCES chunks(chunk_id),
    doc_id      INTEGER NOT NULL REFERENCES documents(doc_id),
    text TEXT NOT NULL, label TEXT NOT NULL, start_char INTEGER NOT NULL, end_char INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS relations (
    relation_id INTEGER PRIMARY KEY AUTOINCREMENT,
    chunk_id    INTEGER NOT NULL REFERENCES chunks(chunk_id),
    doc_id      INTEGER NOT NULL REFERENCES documents(doc_id),
    subject TEXT NOT NULL, relation TEXT NOT NULL, object TEXT NOT NULL, sentence TEXT NOT NULL,
    subject_from_metadata INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS idx_entities_chunk ON entities(chunk_id);
CREATE INDEX IF NOT EXISTS idx_relations_chunk ON relations(chunk_id);
CREATE INDEX IF NOT EXISTS idx_chunks_doc ON chunks(doc_id);
CREATE INDEX IF NOT EXISTS idx_docs_company ON documents(ticker, form_type, period_of_report);
CREATE INDEX IF NOT EXISTS idx_facts_lookup ON facts(cik, concept, period_end);
"""

_DOC_COLUMNS = ["ticker", "company", "cik", "form_type", "doc_type", "accession",
                "filing_date", "period_of_report", "source_url", "license"]


def label_restatement(values: list[float]) -> str:
    """Classify the different values reported for one fact: sign_flip | rounding | material."""
    if len(values) == 2 and values[0] == -values[1]:
        return "sign_flip"
    if max(values) - min(values) <= 0.005 * max(abs(v) for v in values):
        return "rounding"
    return "material"


def normalised_hash(text: str) -> str:
    """Hash after lower-casing and collapsing whitespace, so formatting-only
    differences still count as the same content."""
    norm = re.sub(r"\s+", " ", text.lower()).strip()
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()


class MetadataStore:
    def __init__(self, db_path: Path | str, check_same_thread: bool = True):
        """check_same_thread=False lets one connection serve several threads (Streamlit reruns)."""
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(db_path), check_same_thread=check_same_thread)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript(SCHEMA)
        # Databases created before text was stored: add the columns (old rows keep NULL until re-ingested).
        have = {r["name"] for r in self.conn.execute("PRAGMA table_info(documents)")}
        for col in ("text", "page_offsets_json"):
            if col not in have:
                self.conn.execute(f"ALTER TABLE documents ADD COLUMN {col} TEXT")
        if "uploaded" not in have:  # 1 = added in the demo app; removable to restore the evaluation corpus
            self.conn.execute("ALTER TABLE documents ADD COLUMN uploaded INTEGER NOT NULL DEFAULT 0")
            self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    # ---------- documents ----------
    def find_by_hash(self, content_hash: str) -> Optional[int]:
        row = self.conn.execute("SELECT doc_id FROM documents WHERE content_hash = ?", (content_hash,)).fetchone()
        return row["doc_id"] if row else None

    def add_document(self, doc: Document) -> tuple[int, bool]:
        """Insert a document. Returns (doc_id, is_new). Exact duplicates return the existing id."""
        h = normalised_hash(doc.text)
        existing = self.find_by_hash(h)
        if existing is not None:
            return existing, False
        meta = doc.metadata
        extra = {k: v for k, v in meta.items() if k not in _DOC_COLUMNS}
        cols = ["content_hash", "source_path", "file_format", "n_chars", "extra_json", "text",
                "page_offsets_json"] + _DOC_COLUMNS
        vals = [h, doc.source_path, doc.file_format, len(doc.text), json.dumps(extra), doc.text,
                json.dumps(doc.page_offsets)] + [meta.get(c) for c in _DOC_COLUMNS]
        cur = self.conn.execute(
            f"INSERT INTO documents ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})", vals)
        return cur.lastrowid, True

    # ---------- chunks & facts ----------
    def add_chunks(self, chunks: Iterable[Chunk]) -> int:
        rows = [(c.doc_id, c.chunk_index, c.text, c.char_start, c.char_end, c.section, c.page) for c in chunks]
        self.conn.executemany(
            "INSERT INTO chunks (doc_id, chunk_index, text, char_start, char_end, section, page) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)", rows)
        return len(rows)

    def add_facts(self, doc_id: int, facts: Iterable[Fact]) -> int:
        rows = [(doc_id, f.cik, f.entity_name, f.taxonomy, f.concept, f.label, f.unit, f.value,
                 f.period_start, f.period_end, f.fiscal_year, f.fiscal_period, f.form,
                 f.accession, f.filed, f.frame) for f in facts]
        self.conn.executemany(
            "INSERT INTO facts (doc_id, cik, entity_name, taxonomy, concept, label, unit, value, "
            "period_start, period_end, fiscal_year, fiscal_period, form, accession, filed, frame) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
        return len(rows)

    def stored_text(self, doc_id: int) -> tuple[Optional[str], list]:
        """The extracted text and PDF page offsets saved at ingest (text is None for rows from older runs)."""
        row = self.conn.execute("SELECT text, page_offsets_json FROM documents WHERE doc_id = ?", (doc_id,)).fetchone()
        return row["text"], [tuple(p) for p in json.loads(row["page_offsets_json"] or "[]")]

    def delete_chunks(self, doc_id: int) -> None:
        """Remove a document's chunks with their near-duplicate signatures and pairs, entities and relations."""
        ids = "(SELECT chunk_id FROM chunks WHERE doc_id = ?)"
        self.conn.execute("DELETE FROM entities WHERE doc_id = ?", (doc_id,))
        self.conn.execute("DELETE FROM relations WHERE doc_id = ?", (doc_id,))
        self.conn.execute(f"DELETE FROM near_duplicates WHERE level = 'chunk' AND (id_a IN {ids} OR id_b IN {ids})",
                          (doc_id, doc_id))
        self.conn.execute(f"DELETE FROM minhash_signatures WHERE level = 'chunk' AND item_id IN {ids}", (doc_id,))
        self.conn.execute("DELETE FROM chunks WHERE doc_id = ?", (doc_id,))

    def delete_document(self, doc_id: int) -> None:
        """Remove one document with its chunks and facts (used to re-process a single file).
        Does not commit: the caller commits once the replacement is stored."""
        self.delete_chunks(doc_id)
        self.conn.execute("DELETE FROM near_duplicates WHERE level = 'document' AND ? IN (id_a, id_b)", (doc_id,))
        self.conn.execute("DELETE FROM minhash_signatures WHERE level = 'document' AND item_id = ?", (doc_id,))
        self.conn.execute("DELETE FROM facts WHERE doc_id = ?", (doc_id,))
        self.conn.execute("DELETE FROM documents WHERE doc_id = ?", (doc_id,))

    def document_metadata(self, doc_id: int) -> dict:
        """Return the stored metadata of a document in the form ingest_file() accepts."""
        row = dict(self.conn.execute("SELECT * FROM documents WHERE doc_id = ?", (doc_id,)).fetchone())
        meta = {c: row[c] for c in _DOC_COLUMNS if row.get(c) is not None}
        meta.update(json.loads(row.get("extra_json") or "{}"))
        meta["file_format"] = row["file_format"]
        return meta

    # ---------- facts reported with different values ----------
    def restatement_candidates(self) -> list[dict]:
        """Same company, concept and period reported with different USD values by the 10-K/10-Q filings
        in our corpus, amendments (10-K/A, 10-Q/A) included: they are where restatements are filed
        (companyfacts also holds every older filing; those are left out).
        Blind spot: only us-gaap concepts are checked, so company-specific concepts
        (e.g. Microsoft's own msft: cash-flow lines) are missed."""
        rows = self.conn.execute("""
            SELECT cik, entity_name, concept, period_start, period_end, GROUP_CONCAT(DISTINCT value) vals
            FROM facts
            WHERE unit = 'USD' AND taxonomy = 'us-gaap'
              AND accession IN (SELECT accession FROM documents WHERE form_type IN ('10-K', '10-Q', '10-K/A', '10-Q/A'))
            GROUP BY cik, concept, period_start, period_end
            HAVING COUNT(DISTINCT value) > 1""").fetchall()
        out = []
        for r in rows:
            values = sorted(float(v) for v in r["vals"].split(","))
            out.append({"cik": r["cik"], "entity_name": r["entity_name"], "concept": r["concept"],
                        "period_start": r["period_start"], "period_end": r["period_end"], "values": values,
                        "label": label_restatement(values),
                        "rel_diff": (values[-1] - values[0]) / max(abs(v) for v in values)})
        return out

    # ---------- inspection ----------
    def stats(self) -> dict:
        q = lambda sql: self.conn.execute(sql).fetchone()[0]  # noqa: E731
        return {
            "documents": q("SELECT COUNT(*) FROM documents"),
            "chunks": q("SELECT COUNT(*) FROM chunks"),
            "facts": q("SELECT COUNT(*) FROM facts"),
            "by_format": {r[0]: r[1] for r in self.conn.execute(
                "SELECT file_format, COUNT(*) FROM documents GROUP BY file_format")},
        }
