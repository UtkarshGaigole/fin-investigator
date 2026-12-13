"""Tests for the evidence-dependency test (scripts/eval_dependency.py): selection and removal by document."""
from __future__ import annotations

import copy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from eval_dependency import cited_documents, lost, remove_document, select  # noqa: E402


def ev(eid, source, company="NVDA", kind="chunk"):
    return {"eid": eid, "kind": kind, "chunk_id": int(eid[1:]) if kind == "chunk" else None, "fact_id": None,
            "company": company, "form": "10-Q", "period": "2026-10-25", "location": "Item 2", "source": source,
            "text": f"text of {eid}"}


EVIDENCE = [ev("E1", "nv-q3"), ev("E2", "amd-q3", "AMD"), ev("E3", "nv-q3"), ev("E4", "nv-q2"), ev("E5", "amd-q3", "AMD")]


def record(qid, claims, inferences=()):
    return {"query_id": qid, "evidence": EVIDENCE,
            "facts": [{"text": "f", "evidence": e} for e in claims],
            "inferences": [{"text": "i", "evidence": e} for e in inferences]}


def test_selection_needs_two_documents_in_supported_claims():
    one_doc = record("a", [["E1"], ["E3"]])                    # two items, same accession
    two_docs = record("b", [["E1"]], inferences=[["E1", "E2"]])
    fact_only = record("c", [["E4"], ["E1"]])
    selected = select([one_doc, two_docs, fact_only])
    assert [r["query_id"] for r in selected] == ["b", "c"]
    docs = cited_documents(two_docs)
    assert list(docs) == ["nv-q3", "amd-q3"] and docs["nv-q3"]["eids"] == ["E1"] and docs["amd-q3"]["company"] == "AMD"


def test_uncited_evidence_does_not_count():
    # E2 (AMD) is in the evidence but no supported claim cites it
    assert select([record("a", [["E1"], ["E3"]])]) == []
    assert list(cited_documents(record("a", [["E1", "E3"]]))) == ["nv-q3"]


def test_remove_document_drops_all_its_items_and_keeps_the_rest_intact():
    before = copy.deepcopy(EVIDENCE)
    kept, mapping = remove_document(EVIDENCE, "amd-q3")
    assert EVIDENCE == before                                     # input not changed
    assert [e["eid"] for e in kept] == ["E1", "E2", "E3"]         # renumbered, original order
    assert mapping == {"E1": "E1", "E2": "E3", "E3": "E4"}
    for e in kept:                                                # everything but the E-id unchanged
        orig = next(o for o in EVIDENCE if o["eid"] == mapping[e["eid"]])
        assert {k: v for k, v in e.items() if k != "eid"} == {k: v for k, v in orig.items() if k != "eid"}
    assert all(e["source"] != "amd-q3" for e in kept)


def test_remove_unknown_document_keeps_everything():
    kept, mapping = remove_document(EVIDENCE, "nope")
    assert kept == EVIDENCE and mapping == {f"E{i}": f"E{i}" for i in range(1, 6)}


def test_lost_compares_with_the_control():
    control = {"decision": "accept", "n_supported": 3, "n_inferences": 1, "gaps": []}
    same = {"decision": "accept", "n_supported": 3, "n_inferences": 1, "gaps": []}
    worse = {"decision": "partial", "n_supported": 2, "n_inferences": 0, "gaps": ["no supported claim for AMD"]}
    assert lost(same, control) == []
    assert lost(worse, control) == ["supported claims 3->2", "inference lost", "new gap: no supported claim for AMD"]
    assert lost({**same, "decision": "abstain", "n_supported": 0}, control)[0] == "abstain"
