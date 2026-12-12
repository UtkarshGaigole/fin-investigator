"""Separate evaluation of the claim verifier (requirement F). The verifier itself is frozen and not changed here.

  sheet    Phase A + B. A: every claim of eval/answers/qwen3_4b/ with its verifier verdict; 30 real claims sampled
           stratified by verdict (10 supported, 10 uncertain, 10 rejected = "unsupported"; seed 42; at most 2 per
           question; strata filled scarcest first so the cap can be met). Writes the blind labelling sheet
           eval/verifier_review.md (no verdicts, no scores) and the hidden mapping eval/verifier_claims.csv (empty
           gold column). B: 30 planted errors from supported claims not in the sample (seed 42, each source claim
           used once, original citations kept): 10 number x1.15, 10 company swapped for another of the 5,
           10 period year shifted by +-1. Gold = unsupported, synthetic = yes. Refuses to overwrite labels.
  apply    Reads the ticks of eval/verifier_review.md into the gold column of eval/verifier_claims.csv.
  methods  Phase C (after labelling). Detecting unsupported claims on all 60: our verifier (uncertain counts as
           flagged, decided before seeing results), citation only, NLI only (max entailment over the cited lines
           >= 0.5), LLM self-check (qwen3:4b, think off, temperature 0, JSON {supported}). A failed LLM call counts
           as flagged. Precision / recall / F1 / accuracy for all / real / synthetic and per real stratum; seconds
           per claim. Per-claim predictions: eval/verifier_methods.csv.
  answers  Phase D (no labels; official seeded run1, qwen3_4b_seed42_run1): abstention on unanswerable vs answerable questions (eval/queries.csv); the
           retried questions' final decisions and whether the coverage gap was closed.

  noretry  Seeded run1 against eval/answers/qwen3_4b_seed42_noretry/ (generate_answers.py --no-retry): decisions,
           abstention, supported claims, per question; the retried questions side by side.

  errors   eval/verifier_errors.md: every verifier false positive / negative (official rule) with reason, scored
           lines and, for false negatives, which number / period matched where; plus the secondary
           sensitivity table (uncertain = supported). Reads the saved verdicts; reruns only the verifier.

  diff     Two runs of the same setting (--a, --b): questions whose model output / outcome differs.

Usage:  python scripts/eval_verifier.py sheet | apply | methods | answers | errors
        python scripts/eval_verifier.py noretry [--a NORETRY_DIR --b RETRY_DIR] | diff --a DIR --b DIR
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from investigator.config import load_config  # noqa: E402
from investigator.generation.answer import Evidence  # noqa: E402
from investigator.retrieval.facts_lookup import period_mentions  # noqa: E402
from investigator.verification.verifier import NUMBER, segments  # noqa: E402

ANSWERS = ROOT / "eval" / "answers" / "qwen3_4b"  # frozen first run: source of the labelled claim sample
OFFICIAL = ANSWERS.with_name("qwen3_4b_seed42_run1")  # answer-level results (seed 42, reproducible)
SHEET, CLAIMS, PREDS = ROOT / "eval" / "verifier_review.md", ROOT / "eval" / "verifier_claims.csv", \
    ROOT / "eval" / "verifier_methods.csv"
SEED, PER_STRATUM, PER_QUESTION, PER_MUTATION = 42, 10, 2, 10
LISTS = {"facts": "supported", "inferences": "supported", "uncertain_claims": "uncertain",
         "rejected_claims": "rejected"}
STRATA = ("supported", "uncertain", "rejected")
FIELDS = ["claim_id", "query_id", "source_ref", "synthetic", "stratum", "verdict", "mutation", "claim_type",
          "evidence", "claim_text", "original_text", "gold"]
RULE = ("supported only if every part of the claim (number, company, period, meaning) is stated in, or directly "
        "calculable from, the cited evidence. A period name that doesn't match the cited document's period = "
        "unsupported.")
COMPANY_RX = {  # surface forms of each company in a claim; the replacement uses the short name
    "AAPL": r"Apple(?: Inc\.?)?|AAPL", "MSFT": r"Microsoft(?: Corporation)?|MSFT",
    "NVDA": r"NVIDIA(?: Corporation)?|Nvidia|NVDA", "INTC": r"Intel(?: Corporation)?|INTC",
    "AMD": r"Advanced Micro Devices(?:,? Inc\.?)?|AMD"}
SHORT = {"AAPL": "Apple", "MSFT": "Microsoft", "NVDA": "NVIDIA", "INTC": "Intel", "AMD": "AMD"}


def load_answers(folder: Path = ANSWERS) -> dict[str, dict]:
    return {p.stem: json.load(open(p, encoding="utf-8")) for p in sorted(folder.glob("*.json"))}


def all_claims(answers: dict[str, dict]) -> list[dict]:
    out = []
    for qid, d in answers.items():
        for name, stratum in LISTS.items():
            for i, c in enumerate(d[name]):
                out.append({"query_id": qid, "source_ref": f"{name}[{i}]", "stratum": stratum, "claim": c})
    return out


def sec_link(company: str, source: str, ciks: dict[str, int]) -> str | None:
    if not re.fullmatch(r"\d{10}-\d{2}-\d{6}", source) or company not in ciks:
        return None
    return f"https://www.sec.gov/Archives/edgar/data/{ciks[company]}/{source.replace('-', '')}/{source}-index.htm"


# ---- phase A ----
def sample_real(claims: list[dict], rng: random.Random) -> list[dict]:
    per_q, chosen = Counter(), []
    pools = {s: [c for c in claims if c["stratum"] == s] for s in STRATA}
    for s in sorted(STRATA, key=lambda s: len(pools[s])):  # scarcest stratum first
        pool = pools[s][:]
        rng.shuffle(pool)
        picked = []
        for c in pool:
            if len(picked) == PER_STRATUM:
                break
            if per_q[c["query_id"]] < PER_QUESTION:
                picked.append(c)
                per_q[c["query_id"]] += 1
        if len(picked) < PER_STRATUM:
            sys.exit(f"stratum {s}: only {len(picked)} claims under the {PER_QUESTION}-per-question cap")
        chosen += picked
    return chosen


# ---- phase B ----
def bump_number(text: str) -> str | None:
    """The first checkable number (as the verifier reads it) times 1.15, written in the same style."""
    for m in NUMBER.finditer(text):
        dollar, whole, frac, pct, scale = m.groups()
        value = float(whole.replace(",", "") + (frac or ""))
        if not (dollar or pct or scale or frac or "," in whole) and (value < 100 or 1900 <= value <= 2100):
            continue
        decimals = len(frac) - 1 if frac else 0
        new = f"{value * 1.15:,.{decimals}f}" if "," in whole else f"{value * 1.15:.{decimals}f}"
        start, end = m.start(2), m.end(3) if frac else m.end(2)
        return text[:start] + new + text[end:]
    return None


def swap_company(text: str, cited: set[str], rng: random.Random) -> str | None:
    """The one company the claim names replaced by another of the five that the claim does not cite."""
    named = [t for t, rx in COMPANY_RX.items() if re.search(rf"\b(?:{rx})\b", text)]
    if len(named) != 1:
        return None
    others = [t for t in SHORT if t != named[0] and t not in cited]
    return re.sub(rf"\b(?:{COMPANY_RX[named[0]]})\b", SHORT[rng.choice(others)], text) if others else None


def shift_year(text: str, rng: random.Random) -> str | None:
    """The first period name that holds a four-digit year: the year +-1 (every occurrence of that name)."""
    for _, m in period_mentions(text):
        y = re.search(r"20\d\d", m.group(0))
        if y:
            old = m.group(0)
            new = old[:y.start()] + str(int(y.group(0)) + rng.choice((-1, 1))) + old[y.end():]
            return text.replace(old, new)
    return None


def plant(claims: list[dict], sampled: set[int], rng: random.Random) -> list[dict]:
    pool = [c for c in claims if c["stratum"] == "supported" and id(c) not in sampled]
    rng.shuffle(pool)
    used, out = set(), []
    for mutation in ("year", "company", "number"):  # scarcest eligibility first
        made = 0
        for c in pool:
            if made == PER_MUTATION:
                break
            if id(c) in used:
                continue
            text = c["claim"]["text"]
            cited = {e["company"] for e in c["evidence_items"]}
            new = (shift_year(text, rng) if mutation == "year" else swap_company(text, cited, rng)
                   if mutation == "company" else bump_number(text))
            if new and new != text:
                used.add(id(c))
                out.append({**c, "mutation": mutation, "text": new})
                made += 1
        if made < PER_MUTATION:
            sys.exit(f"only {made} source claims for the {mutation} mutation")
    return out


def cmd_sheet(_args) -> None:
    if CLAIMS.exists() and any(r["gold"] for r in csv.DictReader(open(CLAIMS, encoding="utf-8")) if r["synthetic"] == "no"):
        sys.exit(f"{CLAIMS.name} already holds gold labels; not overwriting")
    cfg = load_config()
    ciks = {c["ticker"]: c["cik"] for c in cfg["corpus"]["companies"]}
    answers = load_answers()
    claims = all_claims(answers)
    for c in claims:
        by_id = {e["eid"]: e for e in answers[c["query_id"]]["evidence"]}
        c["evidence_items"] = [by_id[x] for x in c["claim"]["evidence"] if x in by_id]
    print("claims with a verdict: " + ", ".join(f"{s} {sum(c['stratum'] == s for c in claims)}" for s in STRATA))

    rng = random.Random(SEED)
    real = sample_real(claims, rng)
    synthetic = plant(claims, {id(c) for c in real}, random.Random(SEED))
    order = real[:]
    rng.shuffle(order)  # strata mixed on the sheet

    rows, md = [], [
        "# Verifier review: 30 generated claims", "",
        f"**Labelling rule:** {RULE}", "",
        "Tick exactly one box per claim (`- [x]`). Judge only against the cited evidence shown, not outside "
        "knowledge. The claims are in random order.", ""]
    for i, c in enumerate(order, 1):
        cid, cl = f"R{i:02d}", c["claim"]
        rows.append({"claim_id": cid, "query_id": c["query_id"], "source_ref": c["source_ref"], "synthetic": "no",
                     "stratum": c["stratum"], "verdict": cl["verdict"], "mutation": "", "claim_type": cl["type"],
                     "evidence": " ".join(cl["evidence"]), "claim_text": cl["text"], "original_text": "",
                     "gold": ""})
        md += [f"## {cid}", "", f"**Question ({c['query_id']}):** {answers[c['query_id']]['question']}", "",
               f"**Claim ({cl['type']}):** {cl['text']}", ""]
        if not c["evidence_items"]:
            md += ["*No valid citation.*", ""]
        for e in c["evidence_items"]:
            link = sec_link(e["company"], e["source"], ciks)
            md += [f"**{e['eid']}** — {e['company']} · {e['form']} · period end {e['period']} · {e['location']} · "
                   + (f"[SEC filing]({link})" if link else f"source {e['source']} (no SEC filing)"), "",
                   "```text", e["text"].strip(), "```", ""]
        md += ["- [ ] supported", "- [ ] unsupported", "", "---", ""]
    for i, c in enumerate(synthetic, 1):
        cl = c["claim"]
        rows.append({"claim_id": f"S{i:02d}", "query_id": c["query_id"], "source_ref": c["source_ref"],
                     "synthetic": "yes", "stratum": "synthetic", "verdict": "", "mutation": c["mutation"],
                     "claim_type": cl["type"], "evidence": " ".join(cl["evidence"]), "claim_text": c["text"],
                     "original_text": cl["text"], "gold": "unsupported"})
    SHEET.write_text("\n".join(md), encoding="utf-8")
    with open(CLAIMS, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"real sample: {Counter(c['stratum'] for c in real)}; questions: {len({c['query_id'] for c in real})}")
    print(f"synthetic: {Counter(c['mutation'] for c in synthetic)}")
    print(f"wrote {SHEET.relative_to(ROOT)} and {CLAIMS.relative_to(ROOT)}")


# ---- apply ----
def cmd_apply(_args) -> None:
    labels, problems = {}, []
    for block in re.split(r"^## ", SHEET.read_text(encoding="utf-8"), flags=re.M)[1:]:
        cid = block.split("\n", 1)[0].strip()
        ticked = re.findall(r"^- \[[xX]\] (supported|unsupported)\s*$", block, re.M)
        if len(ticked) != 1:
            problems.append(f"{cid}: {len(ticked)} boxes ticked")
        else:
            labels[cid] = ticked[0]
    rows = list(csv.DictReader(open(CLAIMS, encoding="utf-8")))
    for r in rows:
        if r["synthetic"] == "no":
            r["gold"] = labels.get(r["claim_id"], "")
    with open(CLAIMS, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"gold written for {len(labels)} claims: {Counter(labels.values())}")
    if problems:
        print("not labelled: " + "; ".join(problems))


# ---- phase C ----
LLM_SYSTEM = """You check one claim against the cited evidence only (no outside knowledge).
The claim is supported only if every part of it (number, company, period, meaning) is stated in, or directly
calculable from, the evidence. A period name that does not match the cited document's period means not supported.
Answer JSON: {"supported": true} or {"supported": false}."""
LLM_SCHEMA = {"type": "object", "properties": {"supported": {"type": "boolean"}}, "required": ["supported"]}


def llm_check(claim: dict, cited: list[Evidence], g: dict) -> bool | None:
    """True / False from the model; None when the call or the JSON fails."""
    import requests
    evidence = "\n\n".join(f"[{e.eid}] ({e.cite()})\n{' '.join(e.text.split())}" for e in cited)
    try:
        r = requests.post(f"{g['ollama_url'].rstrip('/')}/api/chat", timeout=g["timeout_s"], json={
            "model": "qwen3:4b", "think": False, "stream": False, "format": LLM_SCHEMA,
            "options": {"temperature": 0, "num_ctx": g["num_ctx"]},
            "messages": [{"role": "system", "content": LLM_SYSTEM},
                         {"role": "user", "content": f"Claim ({claim['type']}): {claim['text']}\n\nEvidence:\n\n{evidence}"}]})
        r.raise_for_status()
        out = json.loads(r.json()["message"]["content"])
        return out["supported"] if isinstance(out.get("supported"), bool) else None
    except Exception:  # noqa: BLE001 - any failure is recorded as "no answer"
        return None


def scores(rows: list[dict], method: str) -> dict:
    tp = sum(r[method] and r["gold"] == "unsupported" for r in rows)
    fp = sum(r[method] and r["gold"] == "supported" for r in rows)
    fn = sum(not r[method] and r["gold"] == "unsupported" for r in rows)
    tn = len(rows) - tp - fp - fn
    p = tp / (tp + fp) if tp + fp else None
    rc = tp / (tp + fn) if tp + fn else None
    f1 = 2 * p * rc / (p + rc) if p and rc else (0.0 if p is not None and rc is not None else None)
    return {"n": len(rows), "tp": tp, "fp": fp, "fn": fn, "tn": tn, "p": p, "r": rc, "f1": f1,
            "acc": (tp + tn) / len(rows) if rows else None}


def cmd_methods(_args) -> None:
    from investigator.contradiction.nli import NLI
    from investigator.retrieval.router import build_router
    from investigator.store.metadata_store import MetadataStore
    from investigator.verification.verifier import Verifier

    rows = list(csv.DictReader(open(CLAIMS, encoding="utf-8")))
    missing = [r["claim_id"] for r in rows if r["gold"] not in ("supported", "unsupported")]
    if missing:
        sys.exit(f"no gold label for {', '.join(missing)}: label {SHEET.name} and run apply first")
    cfg = load_config()
    g = cfg["generation"]
    router = build_router(MetadataStore(cfg["paths"]["database"]), cfg, facts=True)
    nli = NLI()
    verifier = Verifier(cfg, nli, router.facts, router.company_terms)
    answers = load_answers()

    import requests
    requests.post(f"{g['ollama_url'].rstrip('/')}/api/chat", timeout=g["timeout_s"], json={  # warm-up, not timed
        "model": "qwen3:4b", "think": False, "stream": False, "messages": [{"role": "user", "content": "ok"}]})
    nli.probs([("warm-up", "warm-up")])

    methods = ("verifier", "citation", "nli", "llm")
    secs, llm_failures, changed = defaultdict(float), [], []
    for r in rows:
        by_id = {e["eid"]: Evidence(**e) for e in answers[r["query_id"]]["evidence"]}
        claim = {"text": r["claim_text"], "type": r["claim_type"], "evidence": r["evidence"].split()}
        cited = [by_id[x] for x in claim["evidence"] if x in by_id]

        t = time.perf_counter()
        v = verifier.check_claim(claim, by_id)
        secs["verifier"] += time.perf_counter() - t
        r["verifier_verdict"], r["verifier"] = v.verdict, v.verdict != "supported"  # uncertain = flagged
        if r["synthetic"] == "no" and v.verdict != r["verdict"]:
            changed.append(f"{r['claim_id']} stored {r['verdict']} -> rerun {v.verdict}")

        t = time.perf_counter()
        r["citation"] = not cited
        secs["citation"] += time.perf_counter() - t

        t = time.perf_counter()
        segs = segments([e.text for e in cited])
        r["nli_entailment"] = round(max((p["entailment"] for p in nli.probs([(s, claim["text"]) for s in segs])),
                                        default=0.0), 3)
        r["nli"] = r["nli_entailment"] < cfg["verification"]["entailment"]
        secs["nli"] += time.perf_counter() - t

        t = time.perf_counter()
        ok = llm_check(claim, cited, g) if cited else False
        secs["llm"] += time.perf_counter() - t
        if ok is None:
            llm_failures.append(r["claim_id"])
        r["llm_answer"], r["llm"] = ok, ok is not True  # a failed call counts as flagged

    with open(PREDS, "w", newline="", encoding="utf-8") as f:
        cols = ["claim_id", "synthetic", "stratum", "mutation", "gold", "verifier_verdict", "nli_entailment",
                "llm_answer", *methods]
        w = csv.DictWriter(f, cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)

    fmt = lambda x: "  n/a" if x is None else f"{x:5.2f}"  # noqa: E731
    subsets = {"all": rows, "real": [r for r in rows if r["synthetic"] == "no"],
               "synthetic": [r for r in rows if r["synthetic"] == "yes"]}
    print("Detecting unsupported claims (positive = gold unsupported; flagged = predicted unsupported).")
    print("Our verifier: verdict uncertain counts as flagged (fixed before seeing results). LLM: a failed call "
          "counts as flagged.\n")
    for name, sub in subsets.items():
        gold_pos = sum(r["gold"] == "unsupported" for r in sub)
        print(f"{name} (n={len(sub)}, gold unsupported {gold_pos})")
        print(f"  {'method':<10} {'P':>5} {'R':>5} {'F1':>5} {'Acc':>5}   TP FP FN TN")
        for m in methods:
            s = scores(sub, m)
            print(f"  {m:<10} {fmt(s['p'])} {fmt(s['r'])} {fmt(s['f1'])} {fmt(s['acc'])}   "
                  f"{s['tp']:>2} {s['fp']:>2} {s['fn']:>2} {s['tn']:>2}")
        print()
    print("Real claims were sampled stratified by the verifier's verdict (10 per verdict), not in their natural "
          "proportions, so the real-claim numbers above describe this sample; per stratum:")
    for s in STRATA:
        sub = [r for r in subsets["real"] if r["stratum"] == s]
        print(f"  verifier said {s} (n={len(sub)}, gold unsupported {sum(r['gold'] == 'unsupported' for r in sub)})")
        for m in methods:
            sc = scores(sub, m)
            print(f"    {m:<10} flagged {sc['tp'] + sc['fp']:>2}/{len(sub)}  correct {sc['tp'] + sc['tn']:>2}/{len(sub)}"
                  f"  P {fmt(sc['p'])}  R {fmt(sc['r'])}")
    print("\nSynthetic recall per mutation:")
    for mut in ("number", "company", "year"):
        sub = [r for r in subsets["synthetic"] if r["mutation"] == mut]
        print(f"  {mut:<8} " + "  ".join(f"{m} {sum(r[m] for r in sub)}/{len(sub)}" for m in methods))
    print("\nSeconds per claim: " + ", ".join(f"{m} {secs[m] / len(rows):.4f}" for m in methods))
    if llm_failures:
        print(f"LLM calls failed (counted as flagged): {', '.join(llm_failures)}")
    if changed:
        print("Rerun verdict differs from the stored one: " + "; ".join(changed))
    print(f"per-claim predictions: {PREDS.relative_to(ROOT)}")


# ---- phase D ----
def cmd_answers(_args) -> None:
    print(f"answers: eval/answers/{OFFICIAL.name}")
    answers = load_answers(OFFICIAL)
    types = {r["id"]: r["query_type"] for r in csv.DictReader(open(ROOT / "eval" / "queries.csv", encoding="utf-8"))}
    missing = sorted(set(types) - set(answers))
    if missing:
        print(f"no answer file for: {', '.join(missing)}")
    un = [q for q in answers if types.get(q) == "unanswerable"]
    an = [q for q in answers if types.get(q) and types[q] != "unanswerable"]
    abst = lambda qs: [q for q in qs if answers[q]["abstain"]]  # noqa: E731
    print("Abstention (answer field abstain: the model abstained or the verifier left no supported claim)")
    print(f"  unanswerable questions: {len(abst(un))}/{len(un)} abstained (correct abstention "
          f"{len(abst(un)) / len(un):.0%})  [{', '.join(q + ':' + answers[q]['decision'] for q in un)}]")
    print(f"  answerable questions:   {len(abst(an))}/{len(an)} abstained (false abstention "
          f"{len(abst(an)) / len(an):.0%})  [{', '.join(abst(an))}]")
    by_type = defaultdict(list)
    for q in an:
        by_type[types[q]].append(q)
    print("  false abstention by type: " + ", ".join(f"{t} {len(abst(qs))}/{len(qs)}" for t, qs in sorted(by_type.items())))

    retried = [q for q in answers if answers[q]["retried"]]
    print(f"\nRetry (one extra retrieval round after a coverage gap): {len(retried)} questions")
    print("  final decision: " + ", ".join(f"{d} {n}" for d, n in Counter(answers[q]["decision"] for q in retried).most_common()))
    gap = re.compile(r"^no supported (claim for|comparison)")
    closed = [q for q in retried if not any(gap.match(x) for x in answers[q]["decision_reasons"])]
    print(f"  coverage gap closed after the retry: {len(closed)}/{len(retried)} ({', '.join(closed) or '-'})")
    print("  (every retry started from a gap; the pre-retry claims are not saved, so a partly closed gap, e.g. 2 "
          "missing companies -> 1, shows as not closed)")
    for q in retried:
        d = answers[q]
        reasons = "; ".join(d["decision_reasons"])
        print(f"    {q:<5} {types.get(q, '?'):<13} {d['decision']:<8} {reasons}")


def number_trace(claim: dict, cited: list[Evidence], tol: float) -> list[str]:
    """For each checked number of the claim: where it matched (evidence id, line, the evidence number), or the
    two evidence amounts it was derived from (inferences). Mirrors verifier.check_numbers without changing it."""
    from investigator.verification.verifier import _close, number_found, numbers
    out = []
    lines = [(e.eid, s) for e in cited for s in segments([e.text])]
    evidence = [n for e in cited for n in numbers(e.text, skip_trivial=False)]
    for c, _, pct in numbers(claim["text"]):
        what = f"{c:,.6g}{'%' if pct else ''}"
        hits = [(eid, s, v * k) for eid, s in lines for v, scaled, p in numbers(s, skip_trivial=False) if p == pct
                for k in ((1,) if scaled or p else (1, 1e6)) if _close(c, v * k, tol)]
        if hits:
            eid, s, v = hits[0]
            out.append(f"number {what} matched {v:,.6g} in {eid}: \"{s}\"" + (f" (+{len(hits) - 1} more lines)" if len(hits) > 1 else ""))
            continue
        if claim["type"] == "inference":
            values = list(dict.fromkeys(abs(v) for v, _, p in evidence if v and not p))[:200]
            found = None
            for a in values:
                for b in values:
                    if a == b:
                        continue
                    ops = ([("(a-b)/b*100", (a - b) / b * 100), ("a/b*100", a / b * 100)] if pct else
                           [("a/b", a / b), ("a-b", a - b), ("(a-b) in millions", (a - b) * 1e6)])
                    hit = next((name for name, x in ops if _close(c, x, tol)), None)
                    if hit:
                        found = (a, b, hit)
                        break
                if found:
                    break
            if found:
                a, b, op = found
                where = lambda x: next((f"{eid}: \"{s}\"" for eid, s in lines  # noqa: E731
                                        if any(_close(x, v, 1e-9) for v, _, _ in numbers(s, skip_trivial=False))), "?")
                out.append(f"number {what} derived as {op} with a = {a:,.6g} ({where(a)}) and b = {b:,.6g} ({where(b)})")
                continue
        out.append(f"number {what} not matched" if not number_found(c, evidence, tol, pct) else f"number {what} matched")
    return out or ["no checked number in the claim (years and plain integers < 100 are skipped)"]


def period_trace(claim: dict, cited: list[Evidence], facts) -> list[str]:
    """For each period the claim names: the cited line holding it, or the cited period its fiscal end snapped to."""
    from datetime import date
    from investigator.retrieval.facts_lookup import SNAP_DAYS
    out = []
    for kind, m in period_mentions(claim["text"]):
        name = " ".join(m.group(0).lower().split())
        line = next(((e.eid, s) for e in cited for s in segments([e.text]) if name in s.lower()), None)
        if line or name in " ".join(" ".join(e.text for e in cited).lower().split()):
            out.append(f"period '{m.group(0)}' found as text in " + (f"{line[0]}: \"{line[1]}\"" if line else
                       "the cited text (across a line break)"))
            continue
        for e in cited:
            cik = facts.cik.get(e.company)
            p = facts._period(kind, m, facts.fy_anchor.get(cik)) if cik else None
            if p and p.end != date.max and e.period and abs((p.end - date.fromisoformat(e.period[:10])).days) <= SNAP_DAYS:
                out.append(f"period '{m.group(0)}' -> fiscal end about {p.end}, within {SNAP_DAYS} days of {e.eid}'s "
                           f"period end {e.period}")
                break
        else:
            out.append(f"period '{m.group(0)}' not matched")
    return out or ["no period named in the claim"]


def cmd_errors(_args) -> None:
    from investigator.contradiction.nli import NLI
    from investigator.retrieval.router import build_router
    from investigator.store.metadata_store import MetadataStore
    from investigator.verification.verifier import Verifier

    claims = {r["claim_id"]: r for r in csv.DictReader(open(CLAIMS, encoding="utf-8"))}
    rows = [{**claims[r["claim_id"]], **r} for r in csv.DictReader(open(PREDS, encoding="utf-8"))]
    for r in rows:
        r["official"] = r["verifier_verdict"] != "supported"      # uncertain = flagged (the official rule)
        r["secondary"] = r["verifier_verdict"] == "unsupported"   # uncertain = supported (sensitivity only)

    fmt = lambda x: "n/a" if x is None else f"{x:.2f}"  # noqa: E731
    subsets = {"all": rows, "real": [r for r in rows if r["synthetic"] == "no"],
               "synthetic": [r for r in rows if r["synthetic"] == "yes"]}
    table = ["| subset | rule | P | R | F1 | Acc | TP | FP | FN | TN |", "|---|---|---|---|---|---|---|---|---|---|"]
    for name, sub in subsets.items():
        for rule, label in (("official", "uncertain = flagged (official)"), ("secondary", "uncertain = supported")):
            s = scores(sub, rule)
            table.append(f"| {name} (n={s['n']}) | {label} | {fmt(s['p'])} | {fmt(s['r'])} | {fmt(s['f1'])} | "
                         f"{fmt(s['acc'])} | {s['tp']} | {s['fp']} | {s['fn']} | {s['tn']} |")

    cfg = load_config()
    router = build_router(MetadataStore(cfg["paths"]["database"]), cfg, facts=True)
    verifier = Verifier(cfg, NLI(), router.facts, router.company_terms)
    answers = load_answers()
    v = cfg["verification"]

    def block(r: dict, explain: bool) -> list[str]:
        by_id = {e["eid"]: Evidence(**e) for e in answers[r["query_id"]]["evidence"]}
        claim = {"text": r["claim_text"], "type": r["claim_type"], "evidence": r["evidence"].split()}
        cited = [by_id[x] for x in claim["evidence"] if x in by_id]
        chk = verifier.check_claim(claim, by_id)
        head = f"### {r['claim_id']} ({r['query_id']}, {r['claim_type']}" + (
            f", planted {r['mutation']} error)" if r["synthetic"] == "yes" else f", verifier stratum {r['stratum']})")
        md = [head, "", f"- **Claim:** {r['claim_text']}"]
        if r["synthetic"] == "yes":
            md.append(f"- **Original (true) claim:** {r['original_text']}")
        md += [f"- **Gold:** {r['gold']} · **Verdict:** {chk.verdict}"
               + (f" (stored {r['verifier_verdict']})" if chk.verdict != r["verifier_verdict"] else ""),
               f"- **Cited:** " + ", ".join(f"{e.eid} {e.company} {e.form} period end {e.period}, {e.location}" for e in cited),
               f"- **Verifier's reason:** " + "; ".join(chk.reasons),
               f"- **NLI:** entailment {chk.entailment:.3f}, contradiction {chk.contradiction:.3f}"]
        if explain:
            tol = v["inference_tolerance"] if claim["type"] == "inference" else v["number_tolerance"]
            md += ["- **Why it passed:**"] + [f"  - {x}" for x in
                                               number_trace(claim, cited, tol) + period_trace(claim, cited, router.facts)]
        md += [f"- **Scored lines** ({len(chk.scored)}; the lines the contradiction score was taken over):"]
        md += [f"  - `{s}`" for s in chk.scored] or ["  - (none: no line holds one of the claim's numbers / its metric or company)"]
        return md + [""]

    fn = [r for r in rows if r["gold"] == "unsupported" and not r["official"]]
    fp = [r for r in rows if r["gold"] == "supported" and r["official"]]
    md = ["# Verifier errors (official rule: uncertain = flagged)", "",
          f"Positive class = unsupported. {len(fn)} false negatives (unsupported claims the verifier passed), "
          f"{len(fp)} false positives (supported claims the verifier flagged: rejected or uncertain). "
          "Generated by `python scripts/eval_verifier.py errors`; the verifier is unchanged.", "",
          "## False negatives", ""]
    for r in sorted(fn, key=lambda r: (r["synthetic"] == "no", r["mutation"], r["claim_id"])):
        md += block(r, explain=True)
    md += ["## False positives", ""]
    for r in sorted(fp, key=lambda r: (r["verifier_verdict"], r["claim_id"])):
        md += block(r, explain=False)
    md += ["## Secondary analysis: sensitivity to the uncertain rule", "",
           "Not the official result. The official rule, fixed before evaluation, is uncertain = flagged; this table "
           "only shows how much the score depends on that choice.", "", *table, ""]
    out = ROOT / "eval" / "verifier_errors.md"
    out.write_text("\n".join(md), encoding="utf-8")

    print("SECONDARY ANALYSIS (sensitivity; the official rule stays uncertain = flagged)\n")
    print("\n".join(table))
    print(f"\nfalse negatives {len(fn)}: " + ", ".join(f"{r['claim_id']}({r['mutation'] or r['stratum']})" for r in fn))
    print(f"false positives {len(fp)}: " + ", ".join(f"{r['claim_id']}({r['verifier_verdict']})" for r in fp))
    print(f"wrote {out.relative_to(ROOT)}")


def cmd_noretry(args) -> None:
    """A run with retry (--b, default the official seeded run1) against one without (--a, default the seeded
    --no-retry run)."""
    a_dir, b_dir = args.a or "qwen3_4b_seed42_noretry", args.b or OFFICIAL.name
    print(f"no retry = eval/answers/{a_dir}, retry = eval/answers/{b_dir}")
    runs = {"no retry": load_answers(ANSWERS.with_name(a_dir)), "retry": load_answers(ANSWERS.with_name(b_dir))}
    types = {r["id"]: r["query_type"] for r in csv.DictReader(open(ROOT / "eval" / "queries.csv", encoding="utf-8"))}
    qids = [q for q in types if all(q in a for a in runs.values())]
    if len(qids) != len(types):
        sys.exit(f"answers missing for {sorted(set(types) - set(qids))}")
    sup = lambda d: len(d["facts"]) + len(d["inferences"])  # noqa: E731
    un = [q for q in qids if types[q] == "unanswerable"]
    an = [q for q in qids if types[q] != "unanswerable"]
    print(f"Totals over {len(qids)} questions      no retry   retry")
    for d in ("accept", "partial", "abstain"):
        print(f"  decision {d:<22} " + "".join(f"{sum(a[q]['decision'] == d for q in qids):>8}" for a in runs.values()))
    print("  correct abstention (unanswerable) " + "".join(f"{sum(a[q]['abstain'] for q in un):>5}/{len(un)}" for a in runs.values()))
    print("  false abstention (answerable)     " + "".join(f"{sum(a[q]['abstain'] for q in an):>5}/{len(an)}" for a in runs.values()))
    print("  supported claims (total)          " + "".join(f"{sum(sup(a[q]) for q in qids):>8}" for a in runs.values()))
    print("  supported claims (mean/question)  " + "".join(f"{sum(sup(a[q]) for q in qids) / len(qids):>8.2f}" for a in runs.values()))

    retried = [q for q in qids if runs["retry"][q]["retried"]]
    print("\nPer question (* = retried in the retry run; decision / supported claims / abstain)")
    print(f"  {'id':<6}{'type':<14}{'no retry':<22}{'retry':<22}")
    cell = lambda d: f"{d['decision']} / {sup(d)}{' / abst' if d['abstain'] else ''}"  # noqa: E731
    for q in qids:
        print(f"  {q + ('*' if q in retried else ''):<6}{types[q]:<14}{cell(runs['no retry'][q]):<22}{cell(runs['retry'][q]):<22}")

    print(f"\nThe {len(retried)} retried questions: decision without retry -> with retry")
    for q in retried:
        a, b = runs["no retry"][q], runs["retry"][q]
        print(f"  {q:<5} {types[q]:<13} {a['decision']:<8} -> {b['decision']:<8} supported {sup(a)} -> {sup(b)}")
    print("  transitions: " + ", ".join(f"{x}->{y} {n}" for (x, y), n in Counter(
        (runs["no retry"][q]["decision"], runs["retry"][q]["decision"]) for q in retried).most_common()))

    same = [q for q in qids if q not in retried]
    diff = [q for q in same if cell(runs["no retry"][q]) != cell(runs["retry"][q])]
    print(f"\nNot-retried questions should be identical in both runs (temperature 0): "
          f"{len(same) - len(diff)}/{len(same)} identical" + (f"; differ: {', '.join(diff)}" if diff else ""))


def cmd_diff(args) -> None:
    """Two runs of the same setting (--a, --b): questions whose model output or outcome differs; decisions per run."""
    runs = {n: load_answers(ANSWERS.with_name(n)) for n in (args.a, args.b)}
    qids = sorted(set.intersection(*(set(r) for r in runs.values())))
    sup = lambda d: len(d["facts"]) + len(d["inferences"])  # noqa: E731
    output = lambda d: (d["draft_answer"], [(c["text"], c["evidence"]) for k in LISTS for c in d[k]])  # noqa: E731
    outcome = lambda d: (d["decision"], sup(d), d["abstain"], d["retried"])  # noqa: E731
    a, b = runs.values()
    out_diff = [q for q in qids if output(a[q]) != output(b[q])]
    res_diff = [q for q in qids if outcome(a[q]) != outcome(b[q])]
    print(f"{args.a} vs {args.b}: {len(qids)} questions")
    print(f"  model output (answer text, claims, citations) differs: {len(out_diff)}" + (f" ({', '.join(out_diff)})" if out_diff else ""))
    print(f"  outcome (decision, supported claims, abstain, retried) differs: {len(res_diff)}" + (f" ({', '.join(res_diff)})" if res_diff else ""))
    for n, r in runs.items():
        c = Counter(r[q]["decision"] for q in qids)
        print(f"  {n}: " + ", ".join(f"{d} {c[d]}" for d in ("accept", "partial", "abstain"))
              + f"; retried {sum(r[q]['retried'] for q in qids)}; supported claims {sum(sup(r[q]) for q in qids)}")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("command", choices=("sheet", "apply", "methods", "answers", "noretry", "errors", "diff"))
    ap.add_argument("--a", help="answers folder under eval/answers (noretry: the run without retry; diff: first run)")
    ap.add_argument("--b", help="answers folder under eval/answers (noretry: the run with retry; diff: second run)")
    args = ap.parse_args()
    {"sheet": cmd_sheet, "apply": cmd_apply, "methods": cmd_methods, "answers": cmd_answers, "noretry": cmd_noretry, "errors": cmd_errors, "diff": cmd_diff}[args.command](args)


if __name__ == "__main__":
    main()
