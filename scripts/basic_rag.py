"""Basic RAG baseline for the answer-quality evaluation: dense retrieval only (top 8), no facts lookup, no router,
no verifier, no retry, no conflict check. Same model, seed, prompt and JSON schema as generation/answer.py
(its generate() is reused unchanged); only the evidence differs.

answer = the model's own answer; abstain = the model's abstain flag (or a failed call).
Results: eval/answers/basic_rag_seed42/<query_id>.json

Usage:  python scripts/basic_rag.py [--out NAME]
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from investigator.config import load_config  # noqa: E402
from investigator.generation.answer import (ABSTAIN_TEXT, call_ollama, check_citations, generate,  # noqa: E402
                                            number_evidence)
from investigator.retrieval import dense  # noqa: E402
from investigator.store.metadata_store import MetadataStore  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="basic_rag_seed42")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    cfg = load_config()
    g, dn = cfg["generation"], cfg["retrieval"]["dense"]
    k = g["top_k_evidence"]
    out_dir = ROOT / "eval" / "answers" / args.out
    if any(out_dir.glob("*.json")):  # committed runs (some unseeded) cannot be regenerated
        sys.exit(f"{out_dir.relative_to(ROOT)} already contains answers: pass --out NEW_NAME")
    out_dir.mkdir(parents=True, exist_ok=True)

    store = MetadataStore(cfg["paths"]["database"])
    index = dense.load_or_build(store, cfg["paths"]["dense_index"], dn["model"], dn["query_prefix"],
                                dn["batch_size"])[0]
    with open(ROOT / "eval" / "queries.csv", newline="", encoding="utf-8") as f:
        questions = [(r["id"], r["query"]) for r in csv.DictReader(f)]

    call_ollama([{"role": "user", "content": 'Reply with {"answer": "ok", "claims": [], "missing": [], "abstain": false}'}], g)
    print(f"model {g['model']}, seed {g['seed']}, dense top {k}, no facts/router/verifier/retry")
    abstained = 0
    for i, (qid, question) in enumerate(questions, 1):
        t0 = time.perf_counter()
        evidence = number_evidence(store, [cid for cid, _ in index.search(question, k)], [], {})
        t1 = time.perf_counter()
        out, gen_s, stats = generate(question, evidence, cfg)
        facts, inferences, dropped = check_citations(out, evidence)
        abstain = out["abstain"]
        answer = ABSTAIN_TEXT if abstain and len(out["answer"].strip()) < 20 else out["answer"]
        rec = {"query_id": qid, "question": question, "model": g["model"], "variant": "basic_rag",
               "config": {"retrieval": f"dense {dn['model']} top {k}", "seed": g["seed"],
                          "temperature": g["temperature"], "num_ctx": g["num_ctx"]},
               "evidence": [asdict(e) for e in evidence], "answer": answer, "draft_answer": out["answer"],
               "facts": facts, "inferences": inferences, "missing": out["missing"], "abstain": abstain,
               "dropped_citations": dropped, "flags": [out["error"]] if "error" in out else [],
               "tokens": {"prompt": stats.get("prompt_eval_count"), "output": stats.get("eval_count")},
               "latency": {"retrieval_s": round(t1 - t0, 3), "generation_s": round(gen_s, 3),
                           "total_s": round(time.perf_counter() - t0, 3)}}
        (out_dir / f"{qid}.json").write_text(json.dumps(rec, indent=2, ensure_ascii=False), encoding="utf-8")
        abstained += abstain
        print(f"[{i}/{len(questions)}] {qid} {rec['latency']['total_s']:.1f}s abstain={abstain} "
              f"claims={len(facts) + len(inferences)}", flush=True)
    print(f"\n{len(questions)} questions -> {out_dir.relative_to(ROOT)}; abstentions {abstained}")
    store.close()


if __name__ == "__main__":
    main()
