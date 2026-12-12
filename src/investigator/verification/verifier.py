"""Independent verifier (requirement F): checks each generated claim against its cited evidence only. No LLM.

Claim checks
  numbers  money amounts and plain numbers of the claim ("million"/"billion" and commas normalised; years and
           small plain integers such as days are skipped). A percentage is never an amount: it only matches a
           cited percentage. A fact's numbers must appear in the cited evidence (within number_tolerance; a bare
           table number without a scale word is compared as-is or as millions, never as billions). An inference's
           numbers may also be a ratio, difference or percent change of two cited amounts (inference_tolerance).
  period   every period the claim names (facts_lookup.period_mentions: "fiscal 2025", "FY2027", "Q3 2026",
           "third quarter of fiscal 2027") must appear in the cited text, or its fiscal end date (the company's
           fiscal calendar, FactsLookup) must lie within 20 days of a cited item's period end.
  company  every company the claim names (router aliases) must be the company of at least one cited item.
  NLI      the cited texts split into sentences / table lines; the existing NLI cross-encoder with the claim as
           hypothesis. Entailment: max over all lines. Contradiction: max over the lines that contain one of the
           claim's numbers (no number in the claim: the lines naming its metric alias or company); no such line:
           no contradiction check. Unrelated lines (other periods, other items) would otherwise reject true claims.
           The scored lines are recorded.
  verdict  unsupported: numbers, period or company check fails, or contradiction >= threshold;
           supported: no failure and (numbers matched or entailment >= threshold); else uncertain.

Answer-level decision
  coverage  every company the question names has a supported claim (citing its evidence); a comparison question
            has a supported inference.
  decision  abstain (the LLM abstained, or no supported claim) / retrieve_more (coverage gap, retry allowed) /
            accept (all supported, coverage complete) / partial (otherwise: unsupported claims rejected).
Thresholds: config verification (fixed before evaluation, not tuned on test data).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from itertools import permutations

from ..retrieval.facts_lookup import SNAP_DAYS, find_alias, period_mentions
from ..retrieval.router import find_companies

SCALE = {"thousand": 1e3, "million": 1e6, "billion": 1e9, "trillion": 1e12}
NUMBER = re.compile(r"(?<![\w.])(\$\s?)?\(?\s?(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?\s?\)?(\s?%|\s?percent\b)?"
                    r"(?:\s?(thousand|million|billion|trillion)\b)?", re.I)
COMPARISON = re.compile(r"\b(?:compare[sd]?|comparison|versus|vs\.?|than|difference between|relative to)\b", re.I)
SEGMENT = re.compile(r"(?<=[.!?])\s+|\n+")
MAX_SEGMENTS, SEGMENT_CHARS = 48, 400


def numbers(text: str, skip_trivial: bool = True) -> list[tuple[float, bool, bool]]:
    """(value, scaled, percent) of the numbers in a text; scaled = written with a scale word (value already
    multiplied); percent = followed by % or "percent".
    skip_trivial drops years (1900-2100) and plain integers below 100 (days, counts) without $, %, decimals."""
    out = []
    for m in NUMBER.finditer(text):
        dollar, whole, frac, pct, scale = m.groups()
        value = float(whole.replace(",", "") + (frac or ""))
        plain = not (dollar or pct or scale or frac or "," in whole)
        if skip_trivial and plain and (value < 100 or 1900 <= value <= 2100):
            continue
        out.append((value * SCALE[scale.lower()] if scale else value, bool(scale), bool(pct)))
    return out


def _close(a: float, b: float, tol: float) -> bool:
    return abs(abs(a) - abs(b)) <= tol * max(abs(a), abs(b), 1e-12)


def number_found(c: float, evidence: list[tuple[float, bool, bool]], tol: float, pct: bool = False) -> bool:
    """c equals an evidence number of the same kind (percentage or amount); a bare evidence amount (no scale
    word) is compared as-is or as millions (filings report in millions), never as billions."""
    return any(_close(c, v * s, tol) for v, scaled, p in evidence if p == pct
               for s in ((1,) if scaled or p else (1, 1e6)))


def number_derived(c: float, evidence: list[tuple[float, bool, bool]], tol: float, pct: bool = False) -> bool:
    """c is a ratio or difference (amount) or a percent change or share (percentage) of two evidence amounts."""
    values = list(dict.fromkeys(abs(v) for v, _, p in evidence if v and not p))[:200]
    for a, b in permutations(values, 2):
        if pct and (_close(c, (a - b) / b * 100, tol) or _close(c, a / b * 100, tol)):
            return True
        if not pct and (_close(c, a / b, tol) or any(_close(c, (a - b) * s, tol) for s in (1, 1e6))):
            return True
    return False


def segments(texts: list[str]) -> list[str]:
    """Sentences / table lines of the cited texts, long ones cut into windows; at most MAX_SEGMENTS."""
    out = []
    for text in texts:
        for part in SEGMENT.split(text):
            part = " ".join(part.split())
            out += [part[i:i + SEGMENT_CHARS] for i in range(0, len(part), SEGMENT_CHARS)] if part else []
    return out[:MAX_SEGMENTS]


@dataclass
class ClaimCheck:
    verdict: str                                   # supported | unsupported | uncertain
    reasons: list[str] = field(default_factory=list)
    numbers_matched: bool | None = None            # None: the claim has no number to check
    entailment: float = 0.0
    contradiction: float = 0.0
    scored: list[str] = field(default_factory=list)  # lines the contradiction was computed on


@dataclass
class Decision:
    decision: str                                  # accept | partial | retrieve_more | abstain
    missing_companies: list[str] = field(default_factory=list)
    needs_inference: bool = False
    reasons: list[str] = field(default_factory=list)


class Verifier:
    def __init__(self, cfg: dict, nli, facts, company_terms: dict[str, list[str]]):
        v = cfg["verification"]
        self.entail, self.contra = v["entailment"], v["contradiction"]
        self.tol, self.inf_tol = v["number_tolerance"], v["inference_tolerance"]
        self.nli, self.facts, self.company_terms = nli, facts, company_terms

    # ---- claim checks ----
    def check_numbers(self, claim: dict, cited: list) -> tuple[bool | None, list[str]]:
        found = numbers(claim["text"])
        if not found:
            return None, []
        evidence = [n for e in cited for n in numbers(e.text, skip_trivial=False)]
        tol = self.inf_tol if claim["type"] == "inference" else self.tol
        bad = [c for c, _, p in found if not number_found(c, evidence, tol, p)
               and not (claim["type"] == "inference" and number_derived(c, evidence, tol, p))]
        return not bad, [f"number {c:,.6g} not in the cited evidence" for c in bad]

    def check_periods(self, claim: dict, cited: list) -> list[str]:
        text = " ".join(" ".join(e.text for e in cited).lower().split())
        problems = []
        for kind, m in period_mentions(claim["text"]):
            if " ".join(m.group(0).lower().split()) in text:
                continue
            ends = []
            for e in cited:
                cik = self.facts.cik.get(e.company)
                p = self.facts._period(kind, m, self.facts.fy_anchor.get(cik)) if cik else None  # fiscal calendar
                if p and p.end != date.max and e.period:
                    ends.append(p.end)
                    if abs((p.end - date.fromisoformat(e.period[:10])).days) <= SNAP_DAYS:
                        break
            else:
                got = ", ".join(sorted({e.period for e in cited}))
                est = f" (fiscal end about {min(ends)})" if ends else ""
                problems.append(f"period '{m.group(0)}'{est} not in the cited text and not the cited period {got}")
        return problems

    def check_companies(self, claim: dict, cited: list) -> list[str]:
        have = {e.company for e in cited}
        return [f"company {t} named but not cited (cited: {', '.join(sorted(have))})"
                for t in find_companies(claim["text"], self.company_terms) if t not in have]

    def contradiction_lines(self, claim: dict, segs: list[str]) -> list[str]:
        """Lines with one of the claim's numbers; without numbers, lines with its metric alias or company name."""
        found = numbers(claim["text"])
        if found:
            tol = self.inf_tol if claim["type"] == "inference" else self.tol
            return [s for s in segs if any(number_found(c, numbers(s, skip_trivial=False), tol, p) for c, _, p in found)]
        hit = find_alias(claim["text"], getattr(self.facts, "aliases", []))
        terms = ([hit[0]] if hit else []) + [a for t in find_companies(claim["text"], self.company_terms)
                                             for a in self.company_terms[t]]
        return [s for s in segs if any(re.search(rf"\b{re.escape(a)}\b", s, re.I) for a in terms)]

    def check_nli(self, claim: dict, cited: list) -> tuple[float, float, list[str]]:
        """(max entailment over all lines, max contradiction over the scored lines, scored lines)."""
        segs = segments([e.text for e in cited])
        if not segs:
            return 0.0, 0.0, []
        probs = self.nli.probs([(s, claim["text"]) for s in segs])
        scored = set(self.contradiction_lines(claim, segs))
        con = max((p["contradiction"] for s, p in zip(segs, probs) if s in scored), default=0.0)
        return max(p["entailment"] for p in probs), con, [s for s in segs if s in scored]

    def check_claim(self, claim: dict, evidence_by_id: dict) -> ClaimCheck:
        cited = [evidence_by_id[x] for x in claim["evidence"] if x in evidence_by_id]
        if not cited:
            return ClaimCheck("unsupported", ["no valid citation"])
        matched, reasons = self.check_numbers(claim, cited)
        reasons += self.check_periods(claim, cited) + self.check_companies(claim, cited)
        ent, con, scored = self.check_nli(claim, cited)
        if con >= self.contra:
            reasons.append(f"NLI contradiction {con:.2f}")
        if reasons:
            return ClaimCheck("unsupported", reasons, matched, ent, con, scored)
        if matched or ent >= self.entail:
            why = "numbers found in the cited evidence" if matched else f"NLI entailment {ent:.2f}"
            return ClaimCheck("supported", [why], matched, ent, con, scored)
        return ClaimCheck("uncertain", [f"no number matched and NLI entailment {ent:.2f} < {self.entail}"],
                          matched, ent, con, scored)

    # ---- answer level ----
    def decide(self, question: str, abstained: bool, claims: list[dict], evidence_by_id: dict,
               retry_allowed: bool) -> Decision:
        supported = [c for c in claims if c["verdict"] == "supported"]
        if abstained:
            return Decision("abstain", reasons=["the model abstained"])
        covered = {evidence_by_id[x].company for c in supported for x in c["evidence"]}
        missing = [t for t in find_companies(question, self.company_terms) if t not in covered]
        needs_inference = bool(COMPARISON.search(question)) and not any(c["type"] == "inference" for c in supported)
        gap = [f"no supported claim for {t}" for t in missing] + (["no supported comparison"] if needs_inference else [])
        if gap and retry_allowed:
            return Decision("retrieve_more", missing, needs_inference, gap)
        if not supported:
            return Decision("abstain", missing, needs_inference, gap + ["no supported claim"])
        if not gap and len(supported) == len(claims):
            return Decision("accept")
        rejected = len(claims) - len(supported)
        return Decision("partial", missing, needs_inference,
                        gap + ([f"{rejected} claim(s) not supported"] if rejected else []))
