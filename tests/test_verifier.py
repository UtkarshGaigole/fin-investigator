"""Tests for the verifier (src/investigator/verification/verifier.py); NLI and the LLM are stubbed."""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from investigator.generation import answer as A  # noqa: E402
from investigator.retrieval.facts_lookup import FactsLookup  # noqa: E402
from investigator.verification.verifier import Verifier  # noqa: E402

CFG = {"verification": {"entailment": 0.5, "contradiction": 0.5, "number_tolerance": 0.005,
                        "inference_tolerance": 0.01, "max_retries": 1},
       "generation": {"model": "m", "think": False, "temperature": 0, "num_ctx": 8192, "top_k_evidence": 8,
                      "timeout_s": 5},
       "retrieval": {"facts": {"metrics": {"revenue": {"aliases": ["revenue"], "concepts": []}}}}}
TERMS = {"NVDA": ["nvidia", "nvda"], "AMD": ["amd", "advanced micro devices"], "AAPL": ["apple", "aapl"]}
FACTS = SimpleNamespace(  # fiscal years as in the corpus: NVIDIA FY2026 ended 2026-01-25, AMD FY2025 2025-12-27
    cik={"NVDA": 1, "AMD": 2, "AAPL": 3},
    fy_anchor={1: (2026, date(2026, 1, 25)), 2: (2025, date(2025, 12, 27)), 3: (2025, date(2025, 9, 27))},
    _period=lambda kind, m, anchor: FactsLookup._period(None, kind, m, anchor),
    aliases=[("data center revenue", "dc_revenue"), ("revenue", "revenue")])


class StubNLI:
    def probs(self, pairs):
        return [{"entailment": 0.1, "contradiction": 0.1, "neutral": 0.8} for _ in pairs]


V = Verifier(CFG, StubNLI(), FACTS, TERMS)
NV = A.Evidence("E1", "chunk", 1, None, "NVDA", "10-Q", "2026-10-25", "Item 2", "n-1",
                "Revenue by Market Platform Data Center | $107,610 | $89,023 | $51,215")
AM = A.Evidence("E2", "chunk", 2, None, "AMD", "10-Q", "2026-09-26", "Part I", "a-1",
                "Net revenue: Data Center | $8,546 | $4,341 | $21,039")
AP = A.Evidence("E3", "chunk", 3, None, "AAPL", "10-K", "2025-09-27", "Item 8", "p-1",
                "Total net sales | $416,161 | $391,035 | $383,285")
BY_ID = {e.eid: e for e in (NV, AM, AP)}


def claim(text, eids, kind="fact"):
    return {"text": text, "type": kind, "evidence": eids}


def test_numbers_found_not_found_and_ratio():
    ok = V.check_claim(claim("Apple's total net sales in fiscal 2025 were $416,161 million.", ["E3"]), BY_ID)
    assert ok.verdict == "supported" and ok.numbers_matched
    assert V.check_claim(claim("Apple's total net sales in fiscal 2025 were $416.2 billion.", ["E3"]), BY_ID).verdict \
        == "supported"
    bad = V.check_claim(claim("Apple's total net sales in fiscal 2025 were $430,000 million.", ["E3"]), BY_ID)
    assert bad.verdict == "unsupported" and "not in the cited evidence" in bad.reasons[0]
    ratio = claim("NVIDIA's data center revenue was about 12.6 times AMD's.", ["E1", "E2"], "inference")
    assert V.check_claim(ratio, BY_ID).verdict == "supported"
    assert V.check_claim({**ratio, "type": "fact"}, BY_ID).verdict == "unsupported"  # a fact may not calculate


def test_period_checked_against_fiscal_calendar():
    wrong = V.check_claim(claim("NVIDIA's data center revenue for Q3 2026 was $107,610 million.", ["E1"]), BY_ID)
    assert wrong.verdict == "unsupported" and any("period 'Q3 2026'" in r for r in wrong.reasons)
    right = claim("NVIDIA's data center revenue for the third quarter of fiscal 2027 was $107,610 million.", ["E1"])
    assert V.check_claim(right, BY_ID).verdict == "supported"
    amd = claim("AMD's data center revenue for Q3 2026 was $8,546 million.", ["E2"])  # AMD: calendar fiscal year
    assert V.check_claim(amd, BY_ID).verdict == "supported"


def test_company_must_be_cited():
    c = V.check_claim(claim("AMD's data center revenue was $107,610 million.", ["E1"]), BY_ID)
    assert c.verdict == "unsupported" and any("company AMD" in r for r in c.reasons)


def test_coverage_gap_triggers_one_retry_only(monkeypatch):
    calls = {"generate": 0, "more": 0}
    nv_only = {"answer": "x", "abstain": False, "missing": [],
               "claims": [claim("NVIDIA's data center revenue was $107,610 million.", ["E1"]),
                          claim("NVIDIA's gaming revenue was $9,999 million", ["E1"])]}

    def generate(q, evidence, cfg):
        calls["generate"] += 1
        return nv_only, 0.0, {}

    def more(q, missing, evidence, cfg, store, retriever):
        calls["more"] += 1
        assert missing == ["AMD"]
        return []

    monkeypatch.setattr(A, "build_evidence", lambda q, cfg, store, retriever: [NV])
    monkeypatch.setattr(A, "generate", generate)
    monkeypatch.setattr(A, "more_evidence", more)
    monkeypatch.setattr(A, "find_conflicts", lambda *a, **k: ([], []))
    res = A.answer_question("Compare NVIDIA's and AMD's data center revenue.", CFG, None, None, None, verifier=V)
    assert calls == {"generate": 2, "more": 1} and res.retried
    assert res.decision == "partial" and "no supported claim for AMD" in res.decision_reasons
    assert [c["text"] for c in res.facts] == ["NVIDIA's data center revenue was $107,610 million."]
    assert res.draft_answer == "x"  # the model's summary is kept; the answer is rebuilt from supported claims
    assert res.answer == ("NVIDIA's data center revenue was $107,610 million. "
                          "1 claim(s) were removed because the evidence does not support them.")


class ContradictsOtherYear:  # contradicts any line about the prior year, like the unrelated lines of a real chunk
    def probs(self, pairs):
        return [{"entailment": 0.0, "contradiction": 0.9 if "2024" in p else 0.0, "neutral": 0.1} for p, _ in pairs]


def test_contradiction_only_on_lines_with_the_claims_numbers_or_names():
    v = Verifier(CFG, ContradictsOtherYear(), FACTS, TERMS)
    ev = A.Evidence("E9", "chunk", 9, None, "AAPL", "10-K", "2025-09-27", "Item 7", "p-9",
                    "Net sales in fiscal 2024 were $391,035 million.\nTotal net sales | $416,161 | $391,035\n"
                    "Apple's revenue in fiscal 2024 grew.\nServices growth was strong in fiscal 2024.")
    by_id = {"E9": ev}
    c = v.check_claim(claim("Apple's total net sales were $416,161 million.", ["E9"]), by_id)
    assert c.verdict == "supported" and c.contradiction == 0.0
    assert c.scored == ["Total net sales | $416,161 | $391,035"]
    # no number: lines naming the metric alias or the company are scored
    c = v.check_claim(claim("Apple's revenue declined.", ["E9"]), by_id)
    assert c.scored == ["Apple's revenue in fiscal 2024 grew."] and c.verdict == "unsupported"
    # no number and no line names the metric or company: contradiction is not checked
    c = v.check_claim(claim("Margins declined.", ["E9"]), by_id)
    assert c.scored == [] and c.contradiction == 0.0 and c.verdict == "uncertain"


def test_percentages_are_not_amounts_and_bare_numbers_are_never_billions():
    nv = A.Evidence("E7", "chunk", 7, None, "NVDA", "10-Q", "2026-10-25", "Item 2", "n-7",
                    "Net income per diluted share | $2.70 | $2.46 | $1.30 | 10% | 108%")
    c = V.check_claim(claim("NVIDIA's data center revenue was $107,610 million.", ["E7"]), {"E7": nv})
    assert c.verdict == "unsupported" and not c.numbers_matched  # 108% is not 108 billion
    bare = A.Evidence("E8", "chunk", 8, None, "NVDA", "10-Q", "2026-10-25", "Item 2", "n-8", "Units | 108 | 97")
    assert V.check_claim(claim("NVIDIA's revenue was $108 billion.", ["E8"]), {"E8": bare}).verdict == "unsupported"
    pct = claim("NVIDIA's data center revenue grew 21% from the prior quarter.", ["E1"], "inference")
    assert V.check_claim(pct, BY_ID).verdict == "supported"  # 107,610 / 89,023 - 1 = 20.9%
