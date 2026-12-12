"""Tests for entities and relations (src/investigator/extraction/)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from investigator.extraction.relations import metric_mentions  # noqa: E402
from investigator.ingestion.models import Chunk, Document  # noqa: E402
from investigator.retrieval.facts_lookup import alias_table  # noqa: E402
from investigator.store.metadata_store import MetadataStore  # noqa: E402

METRICS = {"revenue": {"aliases": ["revenue", "net revenue", "net sales"], "concepts": []},
           "operating income": {"aliases": ["operating income"], "concepts": []}}


@pytest.fixture(scope="module")
def ex():
    try:
        from investigator.extraction.relations import Extractor
        return Extractor(METRICS)
    except (ImportError, OSError) as e:  # spaCy or its model not installed
        pytest.skip(f"spaCy model not available: {e}")


def rels(ex, text, company="Apple Inc."):
    from investigator.extraction.relations import relations
    return [(r.subject, r.relation, r.object, r.subject_from_metadata) for r in relations(ex.nlp(text), ex.aliases, company)]


def test_metric_mentions_longest_alias_wins():
    found = metric_mentions("Net revenue was $5 billion and operating income $1 billion.", alias_table(METRICS))
    assert [(m, s) for s, _, m in found] == [("revenue", 0), ("operating income", 31)]


def test_entities_keep_only_listed_types(ex):
    from investigator.extraction.entities import KEEP, entities
    found = entities(ex.nlp("Apple reported revenue of $94.9 billion for the quarter ended June 28, 2025, up 10% in China."))
    labels = {label for _, label, _, _ in found}
    assert labels <= set(KEEP) and {"ORG", "MONEY", "PERCENT", "GPE"} <= labels
    text, _, start, end = next(e for e in found if e[1] == "MONEY")
    assert text == "$94.9 billion" and end - start == len(text)


def test_reports_with_org_and_metadata_fallback(ex):
    assert ("Apple", "reports", "revenue: $94.9 billion", 0) in rels(ex, "Apple reported revenue of $94.9 billion.")
    # no ORG in the sentence: the document's company, flagged
    assert rels(ex, "Total net sales were $94.9 billion and operating income was $28.2 billion.") == [
        ("Apple Inc.", "reports", "revenue: $94.9 billion", 1),
        ("Apple Inc.", "reports", "operating income: $28.2 billion", 1)]


def test_acquires_and_partners_with(ex):
    assert ("AMD", "acquires", "ZT Systems", 0) in rels(ex, "In March, AMD completed its acquisition of ZT Systems.")
    assert ("Advanced Micro Devices Inc.", "acquires", "ZT Systems", 1) in rels(
        ex, "We completed the acquisition of ZT Systems in 2025.", "Advanced Micro Devices Inc.")
    assert ("Intel", "partners_with", "Samsung Electronics", 0) in rels(
        ex, "Intel announced a collaboration with Samsung Electronics on advanced packaging.")


def test_store_table_rows_skipped_and_cleanup(ex, tmp_path):
    store = MetadataStore(tmp_path / "t.db")
    texts = ["Apple reported revenue of $94.9 billion.", "Total net sales | $94,036 | $85,777"]
    doc_id, _ = store.add_document(Document(" ".join(texts), "a.htm", "html", {"company": "Apple Inc."}))
    store.add_chunks([Chunk(doc_id, i, t, 0, len(t)) for i, t in enumerate(texts)])
    with store.conn:
        n_ent, n_rel = ex.run_document(store, doc_id)
    assert n_ent > 0 and n_rel == 1  # the table row gets entities but no relations
    assert ex.run_document(store, doc_id) == (n_ent, n_rel)  # re-running replaces, no duplicates
    assert store.conn.execute("SELECT COUNT(*) FROM entities").fetchone()[0] == n_ent
    store.delete_chunks(doc_id)
    assert store.conn.execute("SELECT COUNT(*) FROM entities").fetchone()[0] == 0
    assert store.conn.execute("SELECT COUNT(*) FROM relations").fetchone()[0] == 0
    store.close()
