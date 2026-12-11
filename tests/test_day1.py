"""Day-1 tests: loaders, chunker, store, pipeline, EDGAR helpers (offline, synthetic fixtures).

Run from the project root:  python -m pytest -q
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
FIX = ROOT / "tests" / "fixtures"

from investigator.acquisition.edgar_client import (  # noqa: E402
    find_exhibit_in_index, select_filings, submissions_to_rows)
from investigator.ingestion.chunker import chunk_document  # noqa: E402
from investigator.ingestion.loaders import load_html, load_pdf, load_xbrl_json  # noqa: E402
from investigator.ingestion.pipeline import ingest_file  # noqa: E402
from investigator.store.metadata_store import MetadataStore, normalised_hash  # noqa: E402


# ---------- loaders ----------
def test_html_removes_hidden_xbrl_header():
    doc = load_html(FIX / "sample_10k.html")
    assert "EntityCentralIndexKey" not in doc.text


def test_html_keeps_inline_text_in_one_line():
    doc = load_html(FIX / "sample_10k.html")
    assert "designs, manufactures and markets smartphones" in doc.text


def test_html_table_rows_keep_numbers_with_labels():
    text = load_html(FIX / "sample_10k.html").text
    assert "Net sales | $391,035 | $383,285" in text
    assert "Gross margin percentage | 46.2% | 44.1%" in text
    assert "Other income | (269)" in text


def test_sections_detected_but_toc_rows_ignored():
    doc = load_html(FIX / "sample_10k.html")
    headings = [h for _, h in doc.section_offsets]
    assert headings[0] == "PART I"
    assert "Item 1A. Risk Factors" in headings
    assert headings.count("Item 1A. Risk Factors") == 1   # the TOC table row is not a heading


def test_pdf_page_offsets():
    doc = load_pdf(FIX / "sample_report.pdf")
    assert [p for p, _ in doc.page_offsets] == [1, 2]
    assert "Net income was $93.7 billion." in doc.text


def test_xbrl_facts_parsed():
    doc, facts = load_xbrl_json(FIX / "companyfacts.json")
    assert len(facts) == 3
    rev = [f for f in facts if f.concept == "Revenues"]
    assert rev[0].value == 383285000000 and rev[0].period_start == "2022-09-25"
    shares = [f for f in facts if f.unit == "shares"][0]
    assert shares.period_start is None       # point-in-time fact


# ---------- chunker ----------
def test_chunk_overlap_and_offsets():
    doc = load_html(FIX / "sample_10k.html")
    chunks = chunk_document(doc, doc_id=1, chunk_words=20, overlap_words=5)
    assert len(chunks) > 1
    for c in chunks:
        assert doc.text[c.char_start:c.char_end] == c.text      # offsets point to the exact text
    first_words, second_words = chunks[0].text.split(), chunks[1].text.split()
    assert first_words[-5:] == second_words[:5]                  # 5-word overlap


def test_chunk_section_and_page():
    pdf = load_pdf(FIX / "sample_report.pdf")
    chunks = chunk_document(pdf, doc_id=1, chunk_words=8, overlap_words=0)
    assert chunks[0].page == 1 and chunks[-1].page == 2
    assert chunks[-1].section == "Item 8. Financial Statements"


# ---------- store & pipeline ----------
def test_normalised_hash_ignores_case_and_spacing():
    assert normalised_hash("Net  sales\nrose") == normalised_hash("net sales rose")


def test_pipeline_incremental_and_exact_duplicate(tmp_path):
    store = MetadataStore(tmp_path / "t.db")
    r1 = ingest_file(store, FIX / "sample_10k.html", {"ticker": "AAPL", "form_type": "10-K"}, 20, 5)
    assert r1.status == "added" and r1.n_chunks > 0
    # Same content under another name -> exact duplicate
    copy = tmp_path / "renamed_copy.html"
    copy.write_bytes((FIX / "sample_10k.html").read_bytes())
    r2 = ingest_file(store, copy, {}, 20, 5)
    assert r2.status == "exact_duplicate" and r2.doc_id == r1.doc_id
    # Adding new formats later does not touch existing rows
    before = store.stats()["chunks"]
    r3 = ingest_file(store, FIX / "companyfacts.json", {"ticker": "AAPL"}, 20, 5)
    r4 = ingest_file(store, FIX / "sample_report.pdf", {}, 20, 5)
    stats = store.stats()
    assert r3.n_facts == 3 and r4.status == "added"
    assert stats["chunks"] == before + r4.n_chunks
    assert stats["by_format"] == {"html": 1, "xbrl_json": 1, "pdf": 1}
    row = store.conn.execute("SELECT ticker, form_type FROM documents WHERE doc_id=?", (r1.doc_id,)).fetchone()
    assert tuple(row) == ("AAPL", "10-K")
    store.close()


# ---------- EDGAR helpers ----------
def test_select_filings_keeps_only_results_8k():
    rows = submissions_to_rows(json.loads((FIX / "submissions.json").read_text()))
    assert [r["accessionNumber"] for r in select_filings(rows, "10-K", 2)] == \
        ["0000320193-24-000123", "0000320193-23-000106"]
    eightk = select_filings(rows, "8-K", 4)
    assert len(eightk) == 1 and "2.02" in eightk[0]["items"]


def test_find_exhibit_99_in_index():
    html = (FIX / "edgar_index.html").read_text()
    assert find_exhibit_in_index(html) == "a8-kex991q4202409282024.htm"


# ---------- fixes after the first live run ----------
def test_pdf_fake_bold_is_deduplicated():
    doc = load_pdf(FIX / "fake_bold.pdf")
    assert "All other revenue was $3.6 billion, down $38 million from 2024." in doc.text
    assert "rreevveennuuee" not in doc.text
    assert doc.section_offsets[0][1] == "Item 7. Management's Discussion and Analysis"


def test_delete_and_reingest_keeps_metadata(tmp_path):
    store = MetadataStore(tmp_path / "t.db")
    meta = {"ticker": "INTC", "form_type": "Annual Report", "doc_type": "annual report",
            "license": "Company publication", "custom_note": "kept in extra_json"}
    r1 = ingest_file(store, FIX / "fake_bold.pdf", meta, 20, 5)
    saved = store.document_metadata(r1.doc_id)
    store.delete_document(r1.doc_id)
    assert store.stats()["documents"] == 0 and store.stats()["chunks"] == 0
    r2 = ingest_file(store, FIX / "fake_bold.pdf", saved, 20, 5)
    assert r2.status == "added"
    again = store.document_metadata(r2.doc_id)
    for k, v in meta.items():
        assert again[k] == v
    store.close()


def test_failed_chunking_leaves_no_half_document(tmp_path, monkeypatch):
    import investigator.ingestion.pipeline as pipeline

    def broken(*args, **kwargs):
        raise RuntimeError("chunking failed")
    monkeypatch.setattr(pipeline, "chunk_document", broken)
    store = MetadataStore(tmp_path / "t.db")
    try:
        ingest_file(store, FIX / "sample_10k.html", {}, 20, 5)
    except RuntimeError:
        pass
    assert store.stats()["documents"] == 0
    store.close()


def test_failed_reingest_keeps_old_document(tmp_path):
    store = MetadataStore(tmp_path / "t.db")
    r1 = ingest_file(store, FIX / "fake_bold.pdf", {}, 20, 5)
    before = store.stats()
    try:
        with store.conn:  # same pattern as scripts/reingest_pdfs.py
            store.delete_document(r1.doc_id)
            ingest_file(store, tmp_path / "moved_away.pdf", {}, 20, 5)
    except Exception:
        pass
    assert store.stats() == before
    store.close()
