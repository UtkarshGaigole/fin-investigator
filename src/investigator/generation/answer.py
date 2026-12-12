"""Answer generation (requirements D5, E presentation): a local LLM (Ollama) writes a structured, cited answer from
the retrieved evidence. No verifier yet.

1. build_evidence: the router (config settings, with the XBRL facts lookup) gives the top `top_k_evidence` chunks;
   facts-lookup hits are added as one readable line each. All items are numbered E1..En.
2. generate: Ollama /api/chat with a JSON schema (answer, claims [text, type fact|inference, evidence E-ids],
   missing, abstain). Code checks afterwards, not the LLM: invalid JSON -> one retry, then an error result
   (abstain), and the same for a failed HTTP call (connection error, timeout, HTTP error); cited E-ids that do not exist are removed and recorded; a claim left without a valid citation is
   kept but flagged (unsupported_citation).
4. verify (verification/verifier.py, no LLM): each claim is checked against its cited evidence; supported facts
   and inferences are kept, uncertain claims shown apart, unsupported ones moved to rejected_claims. A coverage
   gap (a named company without a supported claim, or a comparison without a supported inference) triggers one
   extra retrieval round (a sub-query per missing company, multistep.decompose), a new generation and a second
   verification.
3. conflicts: evidence pairs of the same company that mention the same metric (alias table) go through
   contradiction v1; genuine -> conflicts, any other difference label -> explained_differences. At most 10 pairs.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import asdict, dataclass, field
from itertools import combinations

import requests

from ..contradiction.nli import Statement, classify
from ..retrieval.facts_lookup import alias_table, find_alias

MAX_PAIRS = 10
SCHEMA = {
    "type": "object",
    "properties": {
        "answer": {"type": "string"},
        "claims": {"type": "array", "items": {
            "type": "object",
            "properties": {"text": {"type": "string"}, "type": {"type": "string", "enum": ["fact", "inference"]},
                           "evidence": {"type": "array", "items": {"type": "string"}}},
            "required": ["text", "type", "evidence"]}},
        "missing": {"type": "array", "items": {"type": "string"}},
        "abstain": {"type": "boolean"},
    },
    "required": ["answer", "claims", "missing", "abstain"],
}
SYSTEM = """You answer questions about company filings using ONLY the numbered evidence below. No outside knowledge.
Return JSON with: answer (1-3 sentences), claims, missing, abstain.
Rules:
- Every claim cites at least one evidence id, e.g. ["E2"].
- type "fact": stated directly in a single cited passage. type "inference": combines several passages or
  calculates something (a difference, a comparison).
- Keep numbers exactly as written in the evidence, with units and period.
- If the evidence does not answer the question: abstain = true, claims empty or minimal, and list what is missing.
- List in missing every part of the question the evidence does not cover, even when you answer the rest.
- Name periods exactly as the evidence gives them (use the period end dates shown). Do not convert dates into
  quarter or fiscal-year names unless the evidence text itself uses that name.
- If the question asks to compare, add at least one inference claim that states the comparison, citing the
  passages of both sides."""
ABSTAIN_TEXT = "The documents do not contain enough evidence to answer this question."


@dataclass
class Evidence:
    eid: str
    kind: str                # "chunk" | "fact"
    chunk_id: int | None
    fact_id: int | None
    company: str             # ticker
    form: str
    period: str              # period_of_report (chunk) or the fact's end date
    location: str            # section / page (chunk) or "XBRL"
    source: str              # accession, else the file name
    text: str

    def cite(self) -> str:
        return f"{self.company} {self.form}, period {self.period}, {self.location}, {self.source}"


@dataclass
class Result:
    question: str
    model: str
    config: dict
    evidence: list[dict] = field(default_factory=list)
    answer: str = ""
    draft_answer: str = ""                         # the model's own summary; answer is rebuilt from verified claims
    facts: list[dict] = field(default_factory=list)
    inferences: list[dict] = field(default_factory=list)
    conflicts: list[dict] = field(default_factory=list)
    explained_differences: list[dict] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    abstain: bool = False
    dropped_citations: list[dict] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)
    tokens: dict = field(default_factory=dict)  # prompt, output, output_per_s (from Ollama)
    # verifier (verify=True): facts / inferences above then hold only supported claims
    decision: str | None = None                 # accept | partial | abstain (None: not verified)
    decision_reasons: list[str] = field(default_factory=list)
    uncertain_claims: list[dict] = field(default_factory=list)
    rejected_claims: list[dict] = field(default_factory=list)
    retried: bool = False
    latency: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


# ---- 1. evidence ----
class Retriever:
    """Router + indexes + facts lookup, loaded once (the dense model load takes seconds)."""

    def __init__(self, cfg: dict, store, device: str | None = None):
        from ..retrieval import bm25, dense
        from ..retrieval.router import build_router
        bm, dn, fu = cfg["retrieval"]["bm25"], cfg["retrieval"]["dense"], cfg["retrieval"]["fusion"]
        bm_index = bm25.load_or_build(store, cfg["paths"]["bm25_index"], bm["k1"], bm["b"])
        bm_index.remove_query_stopwords = bm["remove_query_stopwords"]
        dn_index = dense.load_or_build(store, cfg["paths"]["dense_index"], dn["model"], dn["query_prefix"],
                                       dn["batch_size"], device)[0]
        self.router = build_router(store, cfg, facts=True)
        self.indexes = {"bm25": bm_index, "dense": dn_index, "facts": self.router.facts}
        self.candidates, self.rrf_k = fu["candidates"], fu["rrf_k"]

    def chunk_ids(self, question: str, k: int) -> list[int]:
        from ..retrieval.router import routed_search
        hits, _ = routed_search(self.router, self.indexes, question, k, self.candidates, self.rrf_k)
        return [cid for cid, _ in hits]

    def facts(self, question: str) -> list:
        return self.router.facts.lookup(question)


def fact_line(hit, company: str) -> str:
    """One readable line for a facts-lookup hit, e.g. "Apple Inc. revenue (Revenues), 2025-06-29 to 2025-09-27:
    102,466 million USD (XBRL, 10-K 0000320193-25-000079)"."""
    v, unit = hit.value, hit.unit
    if unit == "USD/shares":
        value = f"{v:.2f} USD per share"
    elif unit == "USD" and abs(v) >= 1e6:
        value = f"{v / 1e6:,.0f} million USD"
    else:
        value = f"{v:,.2f} {unit}"
    period = f"{hit.start} to {hit.end}" if hit.start else f"as of {hit.end}"
    return f"{company} {hit.metric} ({hit.concept}), {period}: {value} (XBRL, {hit.form} {hit.accession})"


def number_evidence(store, chunk_ids: list[int], fact_hits: list, names: dict[str, str]) -> list[Evidence]:
    """Chunks in rank order, then facts; numbered E1..En in that order."""
    items = []
    for cid in chunk_ids:
        row = store.conn.execute(
            "SELECT c.text, c.section, c.page, d.ticker, d.form_type, d.period_of_report, d.accession, d.source_path "
            "FROM chunks c JOIN documents d USING (doc_id) WHERE c.chunk_id = ?", (cid,)).fetchone()
        if row is None:
            continue
        text, section, page, ticker, form, period, acc, path = row
        location = section or (f"page {page}" if page else "section not recorded")
        source = acc or re.split(r"[\\/]", path or "")[-1]
        items.append(Evidence("", "chunk", cid, None, ticker or "", form or "", period or "", location, source, text))
    for hit in fact_hits:
        row = store.conn.execute("SELECT fact_id FROM facts WHERE accession = ? AND concept = ? AND period_end = ? "
                                 "AND value = ? LIMIT 1", (hit.accession, hit.concept, hit.end, hit.value)).fetchone()
        items.append(Evidence("", "fact", None, row[0] if row else None, hit.ticker, hit.form, hit.end, "XBRL",
                              hit.accession, fact_line(hit, names.get(hit.ticker, hit.ticker))))
    for i, item in enumerate(items, 1):
        item.eid = f"E{i}"
    return items


def build_evidence(question: str, cfg: dict, store, retriever=None) -> list[Evidence]:
    retriever = retriever or Retriever(cfg, store)
    names = {co["ticker"]: co["name"] for co in cfg["corpus"]["companies"]}
    k = cfg["generation"]["top_k_evidence"]
    return number_evidence(store, retriever.chunk_ids(question, k), retriever.facts(question), names)


# ---- 2. generation ----
def prompt(question: str, evidence: list[Evidence]) -> str:
    blocks = [f"[{e.eid}] ({e.cite()})\n{' '.join(e.text.split())}" for e in evidence]
    return f"Question: {question}\n\nEvidence:\n\n" + "\n\n".join(blocks)


def _parse(content: str) -> dict:
    """The model's JSON, checked against the schema's shape; ValueError if it does not fit."""
    out = json.loads(content)
    if not (isinstance(out, dict) and isinstance(out.get("answer"), str) and isinstance(out.get("claims"), list)
            and isinstance(out.get("missing"), list) and isinstance(out.get("abstain"), bool)
            and all(isinstance(c, dict) and isinstance(c.get("text"), str) and isinstance(c.get("evidence"), list)
                    for c in out["claims"])):
        raise ValueError("JSON does not match the answer schema")
    return out


def call_ollama(messages: list[dict], g: dict) -> tuple[str, dict]:
    """(message content, token counts: prompt_eval_count, eval_count, eval_duration in ns)."""
    r = requests.post(f"{g['ollama_url'].rstrip('/')}/api/chat", timeout=g["timeout_s"], json={
        "model": g["model"], "messages": messages, "think": g["think"], "stream": False, "format": SCHEMA,
        "options": {"temperature": g["temperature"], "num_ctx": g["num_ctx"], "seed": g["seed"]},
        "keep_alive": g["keep_alive"]})
    r.raise_for_status()
    body = r.json()
    return body["message"]["content"], {k: body.get(k) for k in ("prompt_eval_count", "eval_count", "eval_duration")}


def generate(question: str, evidence: list[Evidence], cfg: dict) -> tuple[dict, float, dict]:
    """(parsed answer or error result, generation seconds, Ollama token counts of the last call).
    Invalid JSON or a failed HTTP call is retried once."""
    g = cfg["generation"]
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt(question, evidence)}]
    t0, errors, stats, http_failed = time.perf_counter(), [], {}, False
    for _ in range(2):
        try:
            content, stats = call_ollama(messages, g)
            return _parse(content), time.perf_counter() - t0, stats
        except requests.RequestException as e:  # connection error, timeout, HTTP error
            errors.append(f"{type(e).__name__}: {e}")
            http_failed = True
        except (ValueError, KeyError) as e:  # json.JSONDecodeError is a ValueError
            errors.append(f"{type(e).__name__}: {e}")
    what = "Ollama call failed" if http_failed else "invalid JSON"
    return ({"answer": "", "claims": [], "missing": [], "abstain": True,
             "error": f"{what} twice: " + " | ".join(errors)}, time.perf_counter() - t0, stats)


def check_citations(out: dict, evidence: list[Evidence]) -> tuple[list[dict], list[dict], list[dict]]:
    """(facts, inferences, dropped citations). Unknown E-ids are removed; a claim with none left is flagged."""
    valid = {e.eid: e for e in evidence}
    facts, inferences, dropped = [], [], []
    for i, c in enumerate(out.get("claims", [])):
        ids = [str(x).strip() for x in c.get("evidence", [])]
        good = [x for x in ids if x in valid]
        dropped += [{"claim": i, "eid": x} for x in ids if x not in valid]
        claim = {"text": c["text"], "type": c.get("type", ""), "evidence": good,
                 "sources": [valid[x].cite() for x in good], "unsupported_citation": not good}
        (facts if claim["type"] == "fact" else inferences).append(claim)
    return facts, inferences, dropped


# ---- 3. conflicts ----
def statement_text(text: str, alias: str) -> str:
    """The sentence (or table line) of the text that holds the alias, at most 400 characters."""
    parts = re.split(r"(?<=[.!?])\s+|\n+", text)
    hit = next((p for p in parts if alias in p.lower()), text)
    return " ".join(hit.split())[:400]


def metric_pairs(evidence: list[Evidence], aliases: list[tuple[str, str]],
                 cited: set[str] | None = None) -> list[tuple[Evidence, Evidence, str, str, str]]:
    """(a, b, metric, sentence of a, sentence of b) for evidence of the same company naming the same metric.
    With `cited`, only pairs where at least one item is cited by a claim (pairs of uncited evidence are noise)."""
    named = []
    for e in evidence:
        hit = find_alias(e.text, aliases)
        if hit:
            named.append((e, hit))
    pairs = [(a, b, ha[1], statement_text(a.text, ha[0]), statement_text(b.text, hb[0]))
             for (a, ha), (b, hb) in combinations(named, 2) if a.company == b.company and ha[1] == hb[1]
             and (cited is None or a.eid in cited or b.eid in cited)]
    return pairs[:MAX_PAIRS]


def find_conflicts(evidence: list[Evidence], cfg: dict, nli, recast=None,
                   cited: set[str] | None = None) -> tuple[list[dict], list[dict]]:
    aliases = alias_table(cfg["retrieval"]["facts"]["metrics"])
    conflicts, explained = [], []
    for a, b, metric, ta, tb in metric_pairs(evidence, aliases, cited):
        v = classify(Statement(ta, a.company, a.period, a.source), Statement(tb, b.company, b.period, b.source),
                     nli, recast=recast)  # v1: the official contradiction version
        item = {"metric": metric, "label": v.label, "a": {"eid": a.eid, "text": ta, "source": a.cite()},
                "b": {"eid": b.eid, "text": tb, "source": b.cite()}}
        if v.label == "genuine":
            conflicts.append(item)
        elif v.label != "none":
            explained.append({**item, "reason": v.label})
    return conflicts, explained


# ---- all steps ----
def more_evidence(question: str, missing: list[str], evidence: list[Evidence], cfg: dict, store,
                  retriever) -> list[Evidence]:
    """Extra evidence for the companies the answer did not cover: a sub-query per missing company
    (multistep.decompose; the question itself if it does not split), new chunks only, top_k/2 per sub-query so the
    prompt stays inside num_ctx. Numbered after the existing items."""
    from ..retrieval.multistep import decompose
    from ..retrieval.router import find_companies
    terms = retriever.router.company_terms
    subs = [q for q in decompose(question, terms) if set(find_companies(q, terms)) & set(missing)] or [question]
    have = {e.chunk_id for e in evidence if e.chunk_id} | {(e.source, e.text) for e in evidence if e.kind == "fact"}
    k = max(1, cfg["generation"]["top_k_evidence"] // 2)
    names = {co["ticker"]: co["name"] for co in cfg["corpus"]["companies"]}
    new: list[Evidence] = []
    for q in subs:
        ids = [c for c in retriever.chunk_ids(q, 4 * k) if c not in have][:k]
        have |= set(ids)
        for e in number_evidence(store, ids, retriever.facts(q), names):
            if e.kind == "chunk" or (e.source, e.text) not in have:
                have.add((e.source, e.text))
                new.append(e)
    for i, e in enumerate(new, len(evidence) + 1):
        e.eid = f"E{i}"
    return new


def answer_question(question: str, cfg: dict, store, retriever, nli, recast=None, verify: bool = True,
                    verifier=None) -> Result:
    """verify=True runs the verifier (built from the retriever's facts lookup and company names if not given)."""
    g = cfg["generation"]
    res = Result(question, g["model"], {k: g[k] for k in ("model", "think", "temperature", "num_ctx",
                                                          "top_k_evidence", "timeout_s")})
    t0 = time.perf_counter()
    evidence = build_evidence(question, cfg, store, retriever)
    t1 = time.perf_counter()
    out, gen_s, stats = generate(question, evidence, cfg)
    facts, inferences, dropped = check_citations(out, evidence)
    verifier_s = retry_s = 0.0
    if verify:
        if verifier is None:
            from ..verification.verifier import Verifier
            verifier = Verifier(cfg, nli, retriever.router.facts, retriever.router.company_terms)
        tv = time.perf_counter()
        claims, decision = verify_claims(question, out, facts + inferences, evidence, verifier,
                                         retry_allowed=cfg["verification"]["max_retries"] > 0)
        verifier_s += time.perf_counter() - tv
        if decision.decision == "retrieve_more":
            tr = time.perf_counter()
            extra = more_evidence(question, decision.missing_companies, evidence, cfg, store, retriever)
            evidence = evidence + extra
            out, _, stats = generate(question, evidence, cfg)
            facts, inferences, dropped = check_citations(out, evidence)
            tv = time.perf_counter()
            retry_s = tv - tr
            claims, decision = verify_claims(question, out, facts + inferences, evidence, verifier, retry_allowed=False)
            verifier_s += time.perf_counter() - tv
            res.retried = True
            after = ("coverage gap closed" if not (decision.missing_companies or decision.needs_inference)
                     else "coverage gap remains after the retry")  # decision is the post-retry one
            res.decision_reasons.append(f"retry: {len(extra)} new evidence item(s) added; {after}"
                                        if extra else f"retry: no new evidence found; {after}")
        res.decision = decision.decision
        res.decision_reasons += decision.reasons
        facts = [c for c in claims if c["verdict"] == "supported" and c["type"] == "fact"]
        inferences = [c for c in claims if c["verdict"] == "supported" and c["type"] != "fact"]
        res.uncertain_claims = [c for c in claims if c["verdict"] == "uncertain"]
        res.rejected_claims = [c for c in claims if c["verdict"] == "unsupported"]
    res.facts, res.inferences, res.dropped_citations = facts, inferences, dropped
    cited = {x for c in res.facts + res.inferences + res.uncertain_claims + res.rejected_claims for x in c["evidence"]}
    t2 = time.perf_counter()
    res.conflicts, res.explained_differences = find_conflicts(evidence, cfg, nli, recast, cited)
    t3 = time.perf_counter()
    res.evidence = [asdict(e) for e in evidence]
    res.answer, res.missing, res.abstain = out["answer"], out["missing"], out["abstain"] or res.decision == "abstain"
    res.draft_answer = out["answer"]
    if res.abstain and (len(res.answer.strip()) < 20 or res.decision == "abstain"):  # the model often writes "abstain"
        res.answer = ABSTAIN_TEXT
    elif verify:  # the answer says only what the verifier supports
        res.answer = " ".join(t if t.endswith((".", "!", "?")) else t + "."
                              for t in (c["text"].strip() for c in res.facts + res.inferences))
        removed = len(res.rejected_claims) + len(res.uncertain_claims)
        if res.decision == "partial" and removed:
            res.answer += f" {removed} claim(s) were removed because the evidence does not support them."
    if "error" in out:
        res.flags.append(out["error"])
    n_in, n_out, dur = stats.get("prompt_eval_count"), stats.get("eval_count"), stats.get("eval_duration")
    res.tokens = {"prompt": n_in, "output": n_out,
                  "output_per_s": round(n_out / (dur / 1e9), 1) if n_out and dur else None}
    if n_in and n_in >= 0.95 * g["num_ctx"]:
        res.flags.append(f"prompt may be truncated ({n_in} prompt tokens, num_ctx {g['num_ctx']})")
    n_bad = sum(c["unsupported_citation"] for c in facts + inferences + res.rejected_claims)
    if n_bad:
        res.flags.append(f"{n_bad} claim(s) without a valid citation")
    if res.dropped_citations:
        res.flags.append(f"{len(res.dropped_citations)} invalid citation(s) removed")
    res.latency = {"retrieval_s": round(t1 - t0, 3), "generation_s": round(gen_s, 3),
                   "verifier_s": round(verifier_s, 3), "retry_s": round(retry_s, 3),
                   "contradiction_s": round(t3 - t2, 3), "total_s": round(t3 - t0, 3)}
    return res


def verify_claims(question: str, out: dict, claims: list[dict], evidence: list[Evidence], verifier,
                  retry_allowed: bool):
    """Claims with verdict, reasons and NLI scores added; and the answer-level decision."""
    by_id = {e.eid: e for e in evidence}
    checked = []
    for c in claims:
        v = verifier.check_claim(c, by_id)
        checked.append({**c, "verdict": v.verdict, "reasons": v.reasons, "numbers_matched": v.numbers_matched,
                        "entailment": round(v.entailment, 3), "contradiction": round(v.contradiction, 3),
                        "contradiction_scored": v.scored})
    return checked, verifier.decide(question, out["abstain"], checked, by_id, retry_allowed)
