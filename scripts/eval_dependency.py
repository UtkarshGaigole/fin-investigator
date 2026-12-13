"""Evidence-dependency test for requirement D (leave-one-source-out ablation): does the final answer need the
combination of documents, or would one passage do?

1. Selection: the questions of an answer run (default eval/answers/qwen3_4b_seed42_run1/) whose supported claims
   (facts + inferences) cite evidence from >= 2 different documents. A document = an evidence item's `source`
   (the accession, else the file name).
2. For each selected question, on the saved evidence list (no new retrieval):
   control  generate + verify again with the full evidence (Ollama 0.40.22 is not fully deterministic, so the
            ablations are compared with this control, not with the saved run);
   -doc     generate + verify with every evidence item of that document removed. The remaining items are renumbered
            E1..En in their original order (the model sees an ordinary prompt); citations are mapped back to the
            original E-ids and the mapping is recorded.
   Verification runs with retry_allowed=False: a retry would retrieve new evidence. For a run1 question that was
   retried, its saved evidence already holds the retry items, and its final step was exactly this.
3. "Lost" (vs the control): the run abstains, has fewer supported claims, loses the control's supported inference,
   or has a coverage gap the control did not have. A question "depends on the combination" when the control has a
   supported answer and every removal loses something.

Writes eval/dependency/<qid>.json (all runs) and eval/dependency/summary.md (tables + totals). Generator, verifier,
retrieval and config are used unchanged.

Usage:  python scripts/eval_dependency.py [--run qwen3_4b_seed42_run1] [--only q16,q22]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from investigator.generation.answer import Evidence, check_citations, generate, verify_claims  # noqa: E402

GAP_PREFIXES = ("no supported claim for", "no supported comparison")


# ---- selection and removal (pure, tested) ----
def doc_key(e: dict) -> str:
    return e["source"]


def cited_documents(record: dict) -> dict[str, dict]:
    """Documents cited by the supported claims (facts + inferences), in first-cited order:
    source -> {company, form, period, eids}."""
    by_id = {e["eid"]: e for e in record["evidence"]}
    docs: dict[str, dict] = {}
    for c in record["facts"] + record["inferences"]:
        for x in c["evidence"]:
            e = by_id.get(x)
            if e is None:
                continue
            d = docs.setdefault(doc_key(e), {"company": e["company"], "form": e["form"], "period": e["period"],
                                             "eids": []})
            if x not in d["eids"]:
                d["eids"].append(x)
    return docs


def select(records: list[dict], min_docs: int = 2) -> list[dict]:
    return [r for r in records if len(cited_documents(r)) >= min_docs]


def remove_document(evidence: list[dict], source: str) -> tuple[list[dict], dict[str, str]]:
    """The evidence without the items of `source`, renumbered E1..En in the original order (copies; the input is
    not changed), and the mapping new E-id -> original E-id."""
    kept, mapping = [], {}
    for e in evidence:
        if doc_key(e) == source:
            continue
        new = f"E{len(kept) + 1}"
        mapping[new] = e["eid"]
        kept.append({**e, "eid": new})
    return kept, mapping


def lost(run: dict, control: dict) -> list[str]:
    """What this run lost compared with the control (empty: nothing)."""
    why = []
    if run["decision"] == "abstain":
        why.append("abstain")
    if run["n_supported"] < control["n_supported"]:
        why.append(f"supported claims {control['n_supported']}->{run['n_supported']}")
    if control["n_inferences"] and not run["n_inferences"]:
        why.append("inference lost")
    new_gaps = [g for g in run["gaps"] if g not in control["gaps"]]
    if new_gaps:
        why.append("new gap: " + "; ".join(new_gaps))
    return why


# ---- one run ----
def run_once(question: str, evidence: list[dict], mapping: dict[str, str], cfg: dict, verifier) -> dict:
    items = [Evidence(**e) for e in evidence]
    by_orig = {mapping[e["eid"]]: e for e in evidence}
    t0 = time.perf_counter()
    out, gen_s, _ = generate(question, items, cfg)
    facts, inferences, dropped = check_citations(out, items)
    tv = time.perf_counter()
    claims, decision = verify_claims(question, out, facts + inferences, items, verifier, retry_allowed=False)
    ver_s = time.perf_counter() - tv
    for c in claims:
        c["evidence"] = [mapping[x] for x in c["evidence"]]
        c["documents"] = list(dict.fromkeys(doc_key(by_orig[x]) for x in c["evidence"]))
    supported = [c for c in claims if c["verdict"] == "supported"]
    return {
        "decision": "abstain" if out["abstain"] else decision.decision,
        "decision_reasons": decision.reasons,
        "gaps": [r for r in decision.reasons if r.startswith(GAP_PREFIXES)],
        "supported": [{k: c[k] for k in ("text", "type", "evidence", "documents", "reasons")} for c in supported],
        "n_supported": len(supported),
        "n_inferences": sum(c["type"] != "fact" for c in supported),
        "documents": list(dict.fromkeys(d for c in supported for d in c["documents"])),
        "uncertain": len([c for c in claims if c["verdict"] == "uncertain"]),
        "rejected": len([c for c in claims if c["verdict"] == "unsupported"]),
        "missing": out["missing"],
        "draft_answer": out["answer"],
        "flags": ([out["error"]] if "error" in out else []) + ([f"{len(dropped)} invalid citation(s)"] if dropped else []),
        "latency": {"generation_s": round(gen_s, 2), "verifier_s": round(ver_s, 2),
                    "total_s": round(time.perf_counter() - t0, 2)},
    }


def summarise(rec: dict) -> dict:
    """The saved run in the same shape as run_once (for the noise comparison)."""
    claims = rec["facts"] + rec["inferences"]
    by_id = {e["eid"]: e for e in rec["evidence"]}
    return {"decision": rec["decision"], "n_supported": len(claims),
            "n_inferences": len(rec["inferences"]),
            "gaps": [r for r in rec["decision_reasons"] if r.startswith(GAP_PREFIXES)],
            "documents": list(dict.fromkeys(doc_key(by_id[x]) for c in claims for x in c["evidence"]))}


# ---- report tables ----
def short(source: str, docs: dict) -> str:
    d = docs.get(source)
    return f"{d['company']} {d['form']} {d['period']} (`{source}`)" if d else f"`{source}`"


def question_table(q: dict) -> str:
    docs, ctrl = q["documents"], q["control"]
    lines = [f"### {q['query_id']}: {q['question']}", "",
             f"Documents cited in run1: " + "; ".join(short(s, docs) + " " + ",".join(d["eids"]) for s, d in docs.items()),
             "", "| run | decision | supported (inferences) | gaps | documents cited | lost vs control | latency s |",
             "|---|---|---|---|---|---|---|"]

    def row(name, r, loss):
        cited = ", ".join(f"{docs[s]['company']} {docs[s]['form']} {docs[s]['period']}" if s in docs else s
                          for s in r["documents"]) or "–"
        lines.append(f"| {name} | {r['decision']} | {r['n_supported']} ({r['n_inferences']}) | "
                     f"{'; '.join(r['gaps']) or '–'} | {cited} | {loss} | {r['latency']['total_s']} |")
    row("control", ctrl, "–")
    for a in q["ablations"]:
        row(f"− {short(a['removed'], docs)} ({len(a['removed_eids'])} items)", a["run"], "; ".join(a["lost"]) or "**nothing**")
    lines += ["", f"**Verdict:** {q['verdict']}" + (f" — control differs from run1: {q['noise']}" if q["noise"] else ""), ""]
    for name, r in [("control", ctrl)] + [(f"− {a['removed']}", a["run"]) for a in q["ablations"]]:
        lines.append(f"<details><summary>{name}: supported claims</summary>\n")
        for c in r["supported"]:
            lines.append(f"- ({c['type']}) {c['text']} — {', '.join(c['evidence'])} [{', '.join(c['documents'])}]")
        lines.append("\n</details>\n")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="qwen3_4b_seed42_run1")
    ap.add_argument("--only", help="comma-separated query ids")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    from investigator.config import load_config
    from investigator.contradiction.nli import NLI
    from investigator.generation.answer import call_ollama
    from investigator.retrieval.router import build_router
    from investigator.store.metadata_store import MetadataStore
    from investigator.verification.verifier import Verifier

    cfg = load_config()
    store = MetadataStore(cfg["paths"]["database"])
    router = build_router(store, cfg, facts=True)
    verifier = Verifier(cfg, NLI(), router.facts, router.company_terms)
    records = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((ROOT / "eval" / "answers" / args.run).glob("*.json"))]
    chosen = select(records)
    if args.only:
        chosen = [r for r in chosen if r["query_id"] in args.only.split(",")]
    out_dir = ROOT / "eval" / "dependency"
    out_dir.mkdir(exist_ok=True)

    t_start = time.perf_counter()
    call_ollama([{"role": "user", "content": 'Reply with {"answer": "ok", "claims": [], "missing": [], "abstain": false}'}],
                cfg["generation"])
    print(f"warm-up {time.perf_counter() - t_start:.1f}s; {len(chosen)} questions selected", flush=True)
    results = []
    for rec in chosen:
        qid, question, docs = rec["query_id"], rec["question"], cited_documents(rec)
        identity = {e["eid"]: e["eid"] for e in rec["evidence"]}
        control = run_once(question, rec["evidence"], identity, cfg, verifier)
        saved = summarise(rec)
        noise = [f"{k}: run1 {saved[k]} vs control {control[k]}" for k in ("decision", "n_supported", "n_inferences")
                 if saved[k] != control[k]]
        if set(saved["documents"]) != set(control["documents"]):
            noise.append(f"documents cited: run1 {len(saved['documents'])} vs control {len(control['documents'])}")
        ablations = []
        for source, d in docs.items():
            ev, mapping = remove_document(rec["evidence"], source)
            r = run_once(question, ev, mapping, cfg, verifier)
            ablations.append({"removed": source, "removed_eids": [e["eid"] for e in rec["evidence"] if doc_key(e) == source],
                              "mapping": mapping, "run": r, "lost": lost(r, control)})
            print(f"  {qid} -{source}: {r['decision']} {r['n_supported']}({r['n_inferences']}) "
                  f"lost={ablations[-1]['lost'] or 'nothing'} {r['latency']['total_s']}s", flush=True)
        if control["decision"] == "abstain" or not control["n_supported"]:
            verdict = "control has no supported answer (not testable)"
        elif all(a["lost"] for a in ablations):
            verdict = "depends on the combination"
        else:
            verdict = "survives removal of " + ", ".join(short(a["removed"], docs) for a in ablations if not a["lost"])
        q = {"query_id": qid, "question": question, "documents": docs, "run1": saved, "control": control,
             "noise": "; ".join(noise), "ablations": ablations, "verdict": verdict}
        (out_dir / f"{qid}.json").write_text(json.dumps(q, indent=2, ensure_ascii=False), encoding="utf-8")
        results.append(q)
        print(f"{qid}: control {control['decision']} {control['n_supported']}({control['n_inferences']}) -> {verdict}"
              + (f" | noise: {q['noise']}" if noise else ""), flush=True)

    total_s = time.perf_counter() - t_start
    n_runs = sum(1 + len(q["ablations"]) for q in results)
    dep = [q for q in results if q["verdict"] == "depends on the combination"]
    surv = [q for q in results if q["verdict"].startswith("survives")]
    untestable = [q for q in results if q["verdict"].startswith("control has no")]
    noisy = [q for q in results if q["noise"]]
    lines = ["# Evidence-dependency test: tables (generated by scripts/eval_dependency.py)", "",
             f"Run: `{args.run}`; {len(results)} questions, {n_runs} generate+verify runs, {total_s / 60:.1f} min.", "",
             f"- depends on the combination: {len(dep)} ({', '.join(q['query_id'] for q in dep)})",
             f"- survives removal of at least one source: {len(surv)} ({', '.join(q['query_id'] for q in surv)})",
             f"- control without a supported answer: {len(untestable)} ({', '.join(q['query_id'] for q in untestable)})",
             f"- control differs from run1: {len(noisy)} ({', '.join(q['query_id'] for q in noisy)})", ""]
    lines += [question_table(q) for q in results]
    (out_dir / "summary.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"\n{n_runs} runs in {total_s / 60:.1f} min -> eval/dependency/")
    store.close()


if __name__ == "__main__":
    main()
