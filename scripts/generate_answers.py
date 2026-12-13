"""Answer all questions of eval/queries.csv with generation/answer.py; one JSON per question.

One warm-up call first (model load), not counted. Results: eval/answers/<model>/<query_id>.json (":" in the model
name becomes "_"). Prints median and 90th-percentile total latency, abstentions, flagged claims, JSON failures
and Ollama call failures (connection error, timeout, HTTP error).

--no-retry: no extra retrieval round after a coverage gap (verification.max_retries = 0); results go to
eval/answers/<model>_noretry/ so the frozen run is kept. --out NAME: write to eval/answers/NAME/ instead.

Usage:  python scripts/generate_answers.py [--model NAME] [--num-ctx N] [--top-k K] [--no-retry] [--out NAME]
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from investigator.config import load_config  # noqa: E402
from investigator.contradiction.nli import NLI  # noqa: E402
from investigator.contradiction.numbers import RecastCheck  # noqa: E402
from investigator.generation.answer import Retriever, answer_question, call_ollama  # noqa: E402
from investigator.store.metadata_store import MetadataStore  # noqa: E402


def percentile(values: list[float], q: float) -> float:
    """Nearest-rank percentile (q in 0..100)."""
    s = sorted(values)
    return s[max(0, min(len(s) - 1, round(q / 100 * len(s) + 0.5) - 1))]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model")
    ap.add_argument("--num-ctx", type=int)
    ap.add_argument("--top-k", type=int)
    ap.add_argument("--no-retry", action="store_true")
    ap.add_argument("--out")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    cfg = load_config()
    g = cfg["generation"]
    g["model"] = args.model or g["model"]
    g["num_ctx"] = args.num_ctx or g["num_ctx"]
    g["top_k_evidence"] = args.top_k or g["top_k_evidence"]
    if args.no_retry:
        cfg["verification"]["max_retries"] = 0
    out_dir = ROOT / "eval" / "answers" / (args.out or g["model"].replace(":", "_").replace("/", "_")
                                           + ("_noretry" if args.no_retry and not args.out else ""))
    if any(out_dir.glob("*.json")):  # committed runs (some unseeded) cannot be regenerated
        sys.exit(f"{out_dir.relative_to(ROOT)} already contains answers: pass --out NEW_NAME")
    out_dir.mkdir(parents=True, exist_ok=True)

    store = MetadataStore(cfg["paths"]["database"])
    retriever, nli, recast = Retriever(cfg, store), NLI(), RecastCheck(store.conn).later
    with open(ROOT / "eval" / "queries.csv", newline="", encoding="utf-8") as f:
        questions = [(r["id"], r["query"]) for r in csv.DictReader(f)]

    t0 = time.perf_counter()
    call_ollama([{"role": "user", "content": 'Reply with {"answer": "ok", "claims": [], "missing": [], "abstain": false}'}], g)
    print(f"warm-up {time.perf_counter() - t0:.1f}s (not counted); model {g['model']}, num_ctx {g['num_ctx']}, "
          f"top_k {g['top_k_evidence']}, max_retries {cfg['verification']['max_retries']}, seed {g['seed']}")

    totals, abstained, flagged, failures, call_failures, retried = [], 0, 0, 0, 0, 0
    decisions = Counter()
    for i, (qid, question) in enumerate(questions, 1):
        res = answer_question(question, cfg, store, retriever, nli, recast)
        (out_dir / f"{qid}.json").write_text(json.dumps({"query_id": qid, **res.to_dict()}, indent=2, ensure_ascii=False),
                                            encoding="utf-8")
        totals.append(res.latency["total_s"])
        abstained += res.abstain
        decisions[res.decision] += 1
        retried += res.retried
        flagged += sum(c["unsupported_citation"] for c in res.facts + res.inferences)
        failures += any(f.startswith("invalid JSON") for f in res.flags)
        call_failures += any(f.startswith("Ollama call failed") for f in res.flags)
        print(f"[{i}/{len(questions)}] {qid} {res.latency['total_s']:.1f}s decision={res.decision} retried={res.retried} abstain={res.abstain} "
              f"claims={len(res.facts) + len(res.inferences)} flags={len(res.flags)}", flush=True)
    print(f"\n{len(questions)} questions -> {out_dir.relative_to(ROOT)}")
    print(f"latency total: median {statistics.median(totals):.2f}s, p90 {percentile(totals, 90):.2f}s")
    print("decisions: " + ", ".join(f"{d} {decisions[d]}" for d in ("accept", "partial", "retrieve_more", "abstain"))
          + f"; questions with a retry round {retried}")
    print(f"abstentions {abstained}, flagged claims (no valid citation) {flagged}, JSON failures {failures}, "
          f"Ollama call failures {call_failures}")
    store.close()


if __name__ == "__main__":
    main()
