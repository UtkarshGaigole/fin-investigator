"""Ingest one file: load -> duplicate check -> store document -> chunk -> store chunks/facts.

Incremental by design (requirement A7): ingesting a new file only touches that file's rows.
Nothing already stored is re-processed. (Retrieval indexes get the same property on Friday.)
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from ..store.metadata_store import MetadataStore
from ..dedup.minhash import detect_with_config
from .chunker import chunk_document
from .loaders import detect_format, find_sections, load_html, load_pdf, load_txt, load_xbrl_json
from .models import Document

log = logging.getLogger(__name__)


@dataclass
class IngestResult:
    path: str
    doc_id: int
    status: str          # "added" | "exact_duplicate"
    n_chunks: int = 0
    n_facts: int = 0


def ingest_file(store: MetadataStore, path: Path, metadata: dict | None = None,
                chunk_words: int = 250, overlap_words: int = 50, dedup: dict | None = None,
                doc_classifier=None, extractor=None, uploaded: bool = False) -> IngestResult:
    """dedup: config.yaml's dedup section; if given, near-duplicates of the new document and its chunks are
    detected right after it is stored (only the new items are signed: incremental, A7).
    doc_classifier: a DocTypeClassifier (classify/doc_type.py); if given, its prediction fills doc_class
    (A2). For a file uploaded without metadata that is the only type the system has.
    extractor: an extraction.relations.Extractor; if given, the new chunks' entities and relations are stored
    (A4, A5), in the same transaction as the chunks.
    uploaded: mark the document as a demo-app upload (removable), in the same transaction as the document."""
    path = Path(path)
    fmt = (metadata or {}).get("file_format") or detect_format(path)
    facts = []
    if fmt == "html":
        doc = load_html(path, metadata)
    elif fmt == "pdf":
        doc = load_pdf(path, metadata)
    elif fmt == "txt":
        doc = load_txt(path, metadata)
    elif fmt == "xbrl_json":
        doc, facts = load_xbrl_json(path, metadata)
    else:
        raise ValueError(f"Unknown format {fmt}")

    with store.conn:  # document, chunks and facts are saved together or not at all
        doc_id, is_new = store.add_document(doc)
        if not is_new:
            log.info("Exact duplicate of doc %s, skipped: %s", doc_id, path.name)
            return IngestResult(str(path), doc_id, "exact_duplicate")
        if uploaded:
            store.conn.execute("UPDATE documents SET uploaded = 1 WHERE doc_id = ?", (doc_id,))

        n_chunks = 0
        if fmt != "xbrl_json":      # XBRL is structured: stored as facts, not text chunks
            chunks = chunk_document(doc, doc_id, chunk_words, overlap_words)
            n_chunks = store.add_chunks(chunks)
            if doc_classifier and chunks:
                store.conn.execute("UPDATE documents SET doc_class = ? WHERE doc_id = ?",
                                   (doc_classifier.predict_document([c.text for c in chunks]), doc_id))
            if extractor and chunks:
                extractor.run_document(store, doc_id)
        n_facts = store.add_facts(doc_id, facts) if facts else 0
    log.info("Added doc %s (%s): %d chunks, %d facts", doc_id, path.name, n_chunks, n_facts)
    if dedup and fmt != "xbrl_json":
        log.info("Near-duplicates added: %s", detect_with_config(store, dedup))
    return IngestResult(str(path), doc_id, "added", n_chunks, n_facts)


def rechunk_document(store: MetadataStore, doc_id: int, chunk_words: int, overlap_words: int, extractor=None) -> int:
    """Replace a document's chunks using its stored text: no file parsing (chunk-size experiment, req. G).
    Removing the old chunks removes their entities and relations; with an extractor they are made again."""
    text, page_offsets = store.stored_text(doc_id)
    if text is None:
        raise ValueError(f"doc {doc_id} has no stored text: re-ingest it once with scripts/reingest_pdfs.py")
    doc = Document(text, "", "", page_offsets=page_offsets, section_offsets=find_sections(text))
    with store.conn:
        store.delete_chunks(doc_id)
        n = store.add_chunks(chunk_document(doc, doc_id, chunk_words, overlap_words))
        if extractor:
            extractor.run_document(store, doc_id)
        return n
