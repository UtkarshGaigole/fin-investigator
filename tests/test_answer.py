"""Tests for answer generation (src/investigator/generation/answer.py); the Ollama HTTP call is mocked."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from investigator.generation import answer as A  # noqa: E402
from investigator.ingestion.models import Chunk, Document  # noqa: E402
from investigator.retrieval.facts_lookup import FactHit, alias_table  # noqa: E402
from investigator.store.metadata_store import MetadataStore  # noqa: E402

CFG = {"generation": {"ollama_url": "http://x", "model": "m", "think": False, "temperature": 0, "seed": 42, "num_ctx": 8192, "keep_alive": "60m",
                      "top_k_evidence": 8, "timeout_s": 5}}


def ev(eid, company="AAPL", text="", period="2025-09-27"):
    return A.Evidence(eid, "chunk", 1, None, company, "10-K", period, "Item 7", "acc", text)


def test_evidence_numbering_and_sources(tmp_path):
    store = MetadataStore(tmp_path / "t.db")
    ids = []
    for ticker, acc in (("AAPL", "a-1"), ("MSFT", "m-1")):
        doc_id, _ = store.add_document(Document(f"{ticker} text", f"{ticker}.htm", "html",
                                                {"ticker": ticker, "accession": acc, "form_type": "10-K"}))
        store.add_chunks([Chunk(doc_id, 0, f"{ticker} chunk text", 0, 10)])
        ids.append(store.conn.execute("SELECT chunk_id FROM chunks WHERE doc_id = ?", (doc_id,)).fetchone()[0])
    hit = FactHit("AAPL", "revenue", "Revenues", 416161e6, "USD", "2024-09-29", "2025-09-27", "a-2", "2025-10-31", "10-K")
    items = A.number_evidence(store, [ids[1], ids[0]], [hit], {"AAPL": "Apple Inc."})
    assert [(e.eid, e.kind, e.company, e.source) for e in items] == [
        ("E1", "chunk", "MSFT", "m-1"), ("E2", "chunk", "AAPL", "a-1"), ("E3", "fact", "AAPL", "a-2")]
    assert items[0].chunk_id == ids[1] and items[1].chunk_id == ids[0]
    assert items[2].text.startswith("Apple Inc. revenue (Revenues), 2024-09-29 to 2025-09-27: 416,161 million USD")
    assert A.number_evidence(store, [ids[1], ids[0]], [hit], {}) [0].eid == "E1"  # stable on a re-run
    store.close()


def test_invalid_ids_removed_and_claims_flagged():
    out = {"claims": [{"text": "a", "type": "fact", "evidence": ["E1", "E9"]},
                      {"text": "b", "type": "inference", "evidence": ["E7"]}]}
    facts, inferences, dropped = A.check_citations(out, [ev("E1"), ev("E2")])
    assert facts[0]["evidence"] == ["E1"] and not facts[0]["unsupported_citation"]
    assert inferences[0]["evidence"] == [] and inferences[0]["unsupported_citation"]
    assert dropped == [{"claim": 0, "eid": "E9"}, {"claim": 1, "eid": "E7"}]


def test_fact_and_inference_split():
    out = {"claims": [{"text": "x", "type": "fact", "evidence": ["E1"]},
                      {"text": "y", "type": "inference", "evidence": ["E1", "E2"]},
                      {"text": "z", "type": "fact", "evidence": ["E2"]}]}
    facts, inferences, _ = A.check_citations(out, [ev("E1"), ev("E2")])
    assert [c["text"] for c in facts] == ["x", "z"] and [c["text"] for c in inferences] == ["y"]


def test_json_failure_retries_once_then_error(monkeypatch):
    calls = []

    class Resp:
        def __init__(self, content):
            self.content = content

        def raise_for_status(self):
            pass

        def json(self):
            return {"message": {"content": self.content}}

    def post(url, json, timeout):  # noqa: A002 - mirrors requests.post
        calls.append(json)
        return Resp(replies.pop(0))

    monkeypatch.setattr(A.requests, "post", post)
    good = {"answer": "ok", "claims": [], "missing": [], "abstain": False}
    replies = ["not json", json.dumps(good)]
    out, _, _ = A.generate("q", [ev("E1")], CFG)
    assert out == good and len(calls) == 2
    assert calls[0]["format"] == A.SCHEMA and calls[0]["think"] is False and calls[0]["options"]["num_ctx"] == 8192 \
        and calls[0]["keep_alive"] == "60m"
    calls.clear()
    replies = ["{broken", json.dumps({"answer": 1})]
    out, _, _ = A.generate("q", [ev("E1")], CFG)
    assert len(calls) == 2 and out["abstain"] is True and out["error"].startswith("invalid JSON twice")


def test_conflict_pairs_same_company_and_metric_only():
    aliases = alias_table({"revenue": {"aliases": ["revenue", "net sales"]},
                           "net income": {"aliases": ["net income"]}})
    items = [ev("E1", "AAPL", "Total net sales were $94.9 billion."),
             ev("E2", "AAPL", "Revenue was $95 billion. Other text."),
             ev("E3", "MSFT", "Revenue was $92.3 billion."),
             ev("E4", "AAPL", "Net income was $23.4 billion."),
             ev("E5", "AAPL", "No metric here.")]
    pairs = A.metric_pairs(items, aliases)
    assert [(a.eid, b.eid, m) for a, b, m, _, _ in pairs] == [("E1", "E2", "revenue")]
    assert pairs[0][4] == "Revenue was $95 billion."  # only the sentence with the metric


def test_http_error_retries_once_then_error(monkeypatch):
    calls = []

    def post(url, json, timeout):  # noqa: A002 - mirrors requests.post
        calls.append(1)
        raise A.requests.ConnectionError("refused")

    monkeypatch.setattr(A.requests, "post", post)
    out, _, stats = A.generate("q", [ev("E1")], CFG)
    assert len(calls) == 2 and out["abstain"] is True and stats == {}
    assert out["error"].startswith("Ollama call failed twice") and "ConnectionError" in out["error"]


def test_token_counts_stored_and_truncation_flagged(monkeypatch):
    good = {"answer": "ok", "claims": [{"text": "c", "type": "fact", "evidence": ["E1"]}], "missing": [],
            "abstain": False}
    monkeypatch.setattr(A, "build_evidence", lambda q, cfg, store, retriever: [ev("E1")])
    monkeypatch.setattr(A, "find_conflicts", lambda *a, **k: ([], []))
    cfg = {"generation": dict(CFG["generation"], num_ctx=1000)}
    for prompt_tokens, truncated in ((800, False), (960, True)):
        monkeypatch.setattr(A, "call_ollama", lambda messages, g, n=prompt_tokens: (
            json.dumps(good), {"prompt_eval_count": n, "eval_count": 50, "eval_duration": 2_000_000_000}))
        res = A.answer_question("q", cfg, None, None, None, verify=False)
        assert res.tokens == {"prompt": prompt_tokens, "output": 50, "output_per_s": 25.0}
        assert any("prompt may be truncated" in f for f in res.flags) == truncated


def test_conflict_pairs_need_a_cited_item():
    aliases = alias_table({"revenue": {"aliases": ["revenue"]}})
    items = [ev("E1", text="Revenue was $1 billion."), ev("E2", text="Revenue was $2 billion."),
             ev("E3", text="Revenue was $3 billion.")]
    pairs = lambda cited: [(a.eid, b.eid) for a, b, *_ in A.metric_pairs(items, aliases, cited)]
    assert pairs(None) == [("E1", "E2"), ("E1", "E3"), ("E2", "E3")]
    assert pairs({"E3"}) == [("E1", "E3"), ("E2", "E3")]
    assert pairs(set()) == []


def test_short_abstain_answer_replaced(monkeypatch):
    monkeypatch.setattr(A, "build_evidence", lambda q, cfg, store, retriever: [])
    monkeypatch.setattr(A, "find_conflicts", lambda *a, **k: ([], []))
    for text, expected in (("abstain", A.ABSTAIN_TEXT), ("No forecast for fiscal 2030 is given.", None)):
        out = {"answer": text, "claims": [], "missing": ["x"], "abstain": True}
        monkeypatch.setattr(A, "call_ollama", lambda m, g, o=out: (json.dumps(o), {}))
        assert A.answer_question("q", CFG, None, None, None, verify=False).answer == (expected or text)
